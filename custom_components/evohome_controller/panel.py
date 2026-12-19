"""HA panel backend for RF observations and schedule dispatch."""
import asyncio
from copy import deepcopy
import logging
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import HomeAssistantView, KEY_HASS_USER, StaticPathConfig
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from datetime import timedelta

from .const import DOMAIN
from .language import text
from .sources import COMPARISON_ENTITIES, ha_sample, refresh_room
from .planner import DISPATCH_WINDOW, decision, duration, evaluate, temperature, validate
from .controller import MAX_TICK_GAP, number, recent
from .virtual_heat import VirtualHeating, active_override, automatic_rf, sample

LOG = logging.getLogger(__name__)
PANEL = "evohome-lokaal"
URL = "/api/evohome_controller/rooms"
JS = "/evohome-controller-assets/v090.js"
FEEDBACK_WINDOW = 300
SERVICE_TIMEOUT = 10


class ControlBlocked(ValueError):
    """Local validation message that can be shown in the schedule history."""


class PacketLogUnavailable(ValueError):
    """The coordinator cannot supply current RF data."""


def control_limits(state, system, services):
    """Reasons per operation, using the same checks for the panel and dispatch."""
    if not state or state.state in ("unavailable", "unknown") or state.attributes.get("restored"):
        reason = "De gekoppelde RAMSES-zone is niet beschikbaar."
        return {"boost": reason, "reset": reason}
    reset = None if services.has_service("ramses_cc", "reset_zone_mode") else "RAMSES-herstelactie ontbreekt."
    boost = None
    if (not system or system.state != "heat" or system.attributes.get("restored")
            or system.attributes.get("preset_mode") not in ("none", None)):
        boost = "Centrale regeling niet in de normale verwarmingsstand."
    elif state.state not in ("heat", "off", "auto"):
        boost = "Geen verwarmingszone."
    elif state.state == "off" and state.attributes.get("temperature") != state.attributes.get("min_temp", 5):
        boost = "Geen bevestigde minimumstand."
    elif not services.has_service("ramses_cc", "set_zone_mode"):
        boost = "RAMSES-actie voor tijdelijke doelen ontbreekt."
    return {"boost": boost, "reset": reset}


class Runtime:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.store = Store(hass, 1, DOMAIN + "." + entry.entry_id, private=True, atomic_writes=True)
        self.plans = {}
        self.damaged_plans = {}
        self.storage_error = False
        self.lock = asyncio.Lock()
        self.closed = False
        self.timers = []
        self.last = {}
        self.commands = {}
        self.heating = VirtualHeating()
        self.virtual = None

    async def load(self):
        try:
            stored = await self.store.async_load()
            if stored is not None and not isinstance(stored, dict):
                raise ValueError
        except Exception:
            self.storage_error = True
            self.plans.clear()
            self.damaged_plans.clear()
            return
        self.storage_error = False
        self.plans.clear()
        self.damaged_plans.clear()
        for key, plan in (stored or {}).items():
            try:
                if (not isinstance(plan, dict) or type(plan.get("rev")) is not int
                        or plan["rev"] < 0 or type(plan.get("active")) is not bool
                        or any(not number(plan.get(field, 0)) or plan.get(field, 0) < 0
                               for field in ("since", "sent", "manual_until"))):
                    raise ValueError
                if plan["active"] or "points" in plan:
                    validate(plan.get("points"))
                self.plans[key] = plan
            except ValueError:
                # Preserve the original storage entry until this room is edited.
                self.damaged_plans[key] = plan
                self.plans[key] = {"active": False, "rev": 0,
                                   "notice": "Opgeslagen kamerprogramma ongeldig. Voer het opnieuw in."}

    async def simulate(self, _):
        if self.closed:
            return
        now = dt_util.now()
        co = self.entry.runtime_data
        data = co.data if co.last_update_success and co.data else {}
        rooms = data.get("rooms", {})
        self.update_feedback(rooms, now.timestamp())
        targets = {}
        overrides = {}
        for key in rooms.keys() & self.plans.keys():
            plan = self.plans[key]
            event = evaluate(plan.get("points", []), now)
            if event:
                targets[key] = event["target"]
                if plan.get("active"):
                    override = active_override(rooms[key], now.timestamp(), plan.get("manual_until", 0))
                    if override is not None:
                        overrides[key] = override
        try:
            self.virtual = self.heating.step(now.timestamp(), rooms, data.get("floor_request_at"),
                                             plan_targets=targets, overrides=overrides,
                                             relay_report=data.get("relay_report"))
        except ValueError:
            self.heating.stop()
            self.virtual = None

    def climate(self, key):
        obj = self.entry.data["controller"] + "_" + key
        eid = er.async_get(self.hass).async_get_entity_id("climate", "ramses_cc", obj)
        return eid if eid and self.hass.states.get(eid) else None

    def system(self):
        obj = self.entry.data["controller"]
        eid = er.async_get(self.hass).async_get_entity_id("climate", "ramses_cc", obj)
        return self.hass.states.get(eid) if eid else None

    def zone_comparisons(self):
        registry = er.async_get(self.hass)
        readings = []
        for entity in COMPARISON_ENTITIES:
            registration = registry.async_get(entity)
            readings.append(ha_sample(entity, self.hass.states.get(entity),
                                      registration.platform if registration else None))
        return readings

    def update_feedback(self, rooms, now):
        """Only newer RF observations can acknowledge a requested zone state."""
        for key, command in self.commands.items():
            start = command["at"]
            deadline = start + FEEDBACK_WINDOW
            room = rooms.get(key, {})
            mode_at = room.get("mode_at")
            reset = command["target"] is None
            target = room.get("sensors", {}).get("target", {})
            mode_matches = (room.get("mode") == (0 if reset else 4)
                            and (reset or room.get("mode_target") == command["target"]))
            if command["status"] == "observed":
                # A rotated or later read can reveal a contradiction at the very
                # timestamp that supplied our evidence. Later changes are normal.
                if ((mode_at == command["observed_mode_at"] and not mode_matches)
                        or (not reset and target.get("at") == command["observed_target_at"]
                            and target.get("value") != command["target"])):
                    command["status"] = "waiting"
            if command["status"] != "waiting":
                continue
            def observed(at):
                return at is not None and start < at <= min(now, deadline)
            if (observed(mode_at) and mode_matches
                    and (reset or observed(target.get("at"))
                         and target.get("value") == command["target"])):
                command["status"] = "observed"
                command["observed_mode_at"] = mode_at
                command["observed_target_at"] = target.get("at")
            elif now >= deadline or now < start:
                command["status"] = "unconfirmed"

    def snapshot(self, *, include_comparisons=True, allow_outage=False):
        co = self.entry.runtime_data
        now = dt_util.now()
        if not co.last_update_success or not co.data:
            if not allow_outage:
                raise PacketLogUnavailable("Geen toegang tot het pakketlog.")
            return {"outage": True, "storage_error": self.storage_error,
                    "rooms": {}, "changes": [], "system": "unknown",
                    "time": int(now.timestamp()), "timezone": str(now.tzinfo),
                    "missing": {k: p["rev"] for k, p in self.plans.items() if p.get("active")}}
        result = deepcopy(co.data)
        result["storage_error"] = self.storage_error
        self.update_feedback(result["rooms"], now.timestamp())
        if self.virtual and 0 <= now.timestamp() - self.virtual["at"] <= MAX_TICK_GAP:
            result["virtual"] = self.virtual
        system = self.system()
        result["system"] = system.state if system else "unknown"
        result["preset"] = system.attributes.get("preset_mode") if system else None
        for key, room in result["rooms"].items():
            plan = self.plans.get(key, {})
            if "sensors" in room:
                comparisons = self.zone_comparisons() if include_comparisons and key == "00" else ()
                refresh_room(room, now.timestamp(), comparisons)
            room["plan"] = plan
            room["entity"] = self.climate(key)
            state = self.hass.states.get(room["entity"]) if room["entity"] else None
            room["controls"] = control_limits(state, system, self.hass.services)
            room["automatic_rf"] = automatic_rf(room, now.timestamp())
            room["command"] = dict(self.commands[key]) if key in self.commands else None
            mode_at = room.get("mode_at")
            if mode_at is not None and not 0 <= now.timestamp() - mode_at <= 3600:
                room["mode"] = room["mode_at"] = None
            if room.get("mode") is None and room.get("mode_at") is None and state:
                info = state.attributes.get("mode")
                if isinstance(info,dict) and state.state not in ("unknown","unavailable"):
                    room["mode"] = {"follow_schedule":0,"advanced_override":1,
                        "permanent_override":2,"countdown_override":3,
                        "temporary_override":4}.get(info.get("mode"))
                    room["mode_at"] = None
            room["model"] = decision(room, plan, now)
            room["notice"] = self.last.get(key, plan.get("notice",""))
        result["time"] = int(now.timestamp())
        result["timezone"] = str(now.tzinfo)
        result["missing"] = {k:p["rev"] for k,p in self.plans.items() if k not in result["rooms"] and p.get("active")}
        return result

    def service_request(self, key, target, minutes):
        if self.closed:
            raise ControlBlocked("De integratie is gestopt.")
        eid = self.climate(key)
        state = self.hass.states.get(eid) if eid else None
        reason = control_limits(state, self.system(), self.hass.services)["reset" if target is None else "boost"]
        if reason:
            raise ControlBlocked(reason)
        data = {"entity_id":eid}
        action = "reset_zone_mode"
        if target is not None:
            if type(minutes) is not int or not 5 <= minutes <= 1440:
                raise ValueError("Ongeldige duur.")
            target = temperature(target)
            low, high = state.attributes.get("min_temp", 5), state.attributes.get("max_temp", 35)
            if not number(low) or not number(high) or not low <= target <= high:
                raise ControlBlocked("Temperatuur buiten de grenzen van de kamer.")
            action = "set_zone_mode"
            data.update(mode="temporary_override", setpoint=target,
                        duration={"minutes":minutes})
        return action, data

    async def send(self, key, target=None, minutes=None, *, requested=None):
        co = self.entry.runtime_data
        if requested is not None and (
                not recent(requested, dt_util.now().timestamp(), SERVICE_TIMEOUT)
                or not co.last_update_success or key not in (co.data or {}).get("rooms", {})):
            raise ControlBlocked("Zone of tijd gewijzigd tijdens opslaan. Ververs de status.")
        action, data = self.service_request(key, target, minutes)
        # Store before awaiting HA. A transport exception can follow delivery.
        self.commands[key] = {"at": dt_util.now().timestamp(), "target": target,
                              "minutes": minutes, "status": "waiting"}
        try:
            await self.hass.services.async_call("ramses_cc", action, data, blocking=True)
        except Exception as exc:
            raise RuntimeError("Ontvangst van de zoneopdracht is onzeker.") from exc

    async def persist(self, key, value):
        updated = {**self.plans,key:value}
        stored = {**updated, **self.damaged_plans, key: value}
        await self.store.async_save(stored)
        if await self.store.async_load() != stored:
            raise RuntimeError("De programmaopslag bevestigt de wijziging niet.")
        self.damaged_plans.pop(key, None)
        self.plans = updated

    async def change(self, body):
        async with self.lock:
            if self.closed or not isinstance(body,dict):
                raise ValueError("Ongeldig verzoek.")
            if self.storage_error:
                raise RuntimeError("Programmaopslag onbeschikbaar.")
            key = body.get("key")
            if not isinstance(key,str):
                raise ValueError("Kies een kamer.")
            op = body.get("op")
            plan = self.plans.get(key,{})
            rev = plan.get("rev",0)
            if type(body.get("rev")) is not int or body["rev"] != rev:
                raise ValueError("Programma is gewijzigd. Open de kamer opnieuw.")
            if op == "delete" and plan and not plan.get("active") and body.get("confirm") is True:
                await self.persist(key, {"rev":rev+1,"active":False,
                                         "manual_until":plan.get("manual_until", 0)})
                self.last[key] = "Proefprogramma gewist."
                return
            if op == "pause" and plan:
                await self.persist(key,{**plan,"active":False,"rev":rev+1})
                self.last[key] = "Gepauzeerd. Een lopende tijdelijke instelling eindigt vanzelf."
                return
            room = self.snapshot(include_comparisons=False)["rooms"].get(key)
            if not room:
                raise ValueError("Onbekende kamer.")
            if op == "save":
                points = validate(body.get("points"))
                await self.persist(key, {"points":points, "rev":rev+1, "active":False,
                                         "manual_until":plan.get("manual_until", 0)})
                self.last[key] = "Proefprogramma opgeslagen. Automatische opdrachten staan uit."
                return
            if body.get("confirm") is not True:
                raise ValueError("Bevestiging nodig.")
            if op == "enable" and plan.get("points") and room["entity"]:
                validate(plan["points"])
                await self.persist(key,{**plan,"rev":rev+1,"active":True,"since":dt_util.now().timestamp()})
                self.last[key] = "Actief vanaf het volgende schakelmoment."
            elif op in ("boost", "reset"):
                target = minutes = None
                requested = dt_util.now().timestamp()
                updated = {**plan, "rev": rev+1, "active": plan.get("active", False)}
                if op == "boost":
                    target, minutes = temperature(body.get("target")), body.get("minutes")
                    if type(minutes) is not int or minutes not in (5,30,60,120):
                        raise ValueError("Ongeldige tijdsduur.")
                    updated["manual_until"] = requested + minutes * 60
                else:
                    updated.update(active=False, manual_until=requested)
                self.service_request(key, target, minutes)
                await self.persist(key, updated)
                await asyncio.wait_for(self.send(key, target, minutes, requested=requested), SERVICE_TIMEOUT)
                self.last[key] = ("Tijdelijke opdracht verstuurd. Controleer het RF-doel."
                                  if op == "boost" else "Evohome-programma aangevraagd.")
            else:
                raise ValueError("Actie niet beschikbaar.")

    async def tick(self, _):
        if self.closed or self.lock.locked():
            return
        if self.storage_error:
            async with self.lock:
                await self.load()
        for key in list(self.plans):
            async with self.lock:
                if self.closed:
                    return
                try:
                    await self.dispatch_due(key)
                except Exception as exc:
                    # No retry of a durably claimed slot, even after uncertain delivery.
                    LOG.warning("Opslag of verwerking zoneprogramma mislukt: %s", type(exc).__name__)
                    self.last[key] = "Programmafout. Controleer opslag en terugmelding."

    async def dispatch_due(self, key):
        plan = self.plans[key]
        co = self.entry.runtime_data
        if not plan.get("active") or not co.last_update_success or key not in (co.data or {}).get("rooms", {}):
            return
        now = dt_util.now()
        model = decision({}, plan, now)
        if "due" not in model:
            return
        event = model["event"]
        previous_slot = plan.get("sent", 0)
        hold = plan.get("manual_until", 0)
        if previous_slot or hold:
            # The physical temporary period can finish between two RF polls.
            # Leave this slot unclaimed while awaiting automatic mode, so a
            # later timer can still use the remainder of the dispatch window.
            room = co.data["rooms"][key]
            at = room.get("mode_at")
            if hold and event["start"] < hold:
                self.last[key] = "Geen opdracht verstuurd. Handbediening loopt nog op dit schakelmoment."
                return
            if (not automatic_rf(room, now.timestamp()) or at <= hold
                    or previous_slot and at <= previous_slot + DISPATCH_WINDOW):
                self.last[key] = "Geen opdracht verstuurd. Automatische RF-terugmelding ontbreekt."
                return
        plan = {**plan, "sent": event["start"], "notice": "Opdracht niet bevestigd"}
        await self.persist(key, plan)
        try:
            await asyncio.wait_for(self.send_due(key, event, previous_slot), SERVICE_TIMEOUT)
            note = "Tijdelijke instelling verstuurd"
        except (ControlBlocked, ValueError) as exc:
            LOG.warning("Gepland schakelmoment geblokkeerd")
            note = f"Overgeslagen. {exc}"
        except Exception as exc:
            LOG.warning("Geplande opdracht onbevestigd: %s", type(exc).__name__)
            note = "Opdracht onbevestigd. Controleer de RF-terugmelding."
        self.last[key] = now.strftime("%H:%M · ") + note
        await self.persist(key, {**plan, "notice": self.last[key]})

    async def send_due(self, key, event, previous_slot):
        # Re-read clock, coordinator, override and HA state inside the timeout task.
        now = dt_util.now()
        stamp = now.timestamp()
        if self.closed or not 0 <= stamp - event["start"] < DISPATCH_WINDOW:
            raise ControlBlocked("De integratie is gestopt of het schakelmoment is verstreken.")
        co = self.entry.runtime_data
        room = (co.data or {}).get("rooms", {}).get(key, {}) if co.last_update_success else {}
        sensors = room.get("sensors", {})
        if (sample(sensors.get("primary", {})).current(stamp, -30, 60) is None
                or sample(sensors.get("target", {})).current(stamp, 5, 35) is None):
            raise ControlBlocked("Controleer de primaire temperatuur en het RF-doel.")
        at = room.get("mode_at")
        hold = self.plans[key].get("manual_until", 0)
        if hold and (event["start"] < hold or at is None or at <= hold):
            raise ControlBlocked("Wacht op automatische RF-terugmelding na de handbediening.")
        if not automatic_rf(room, stamp):
            raise ControlBlocked("Actuele automatische RF-modus en overeenstemmend RF-doel vereist.")
        if previous_slot and at <= previous_slot + DISPATCH_WINDOW:
            raise ControlBlocked("Geen nieuwe automatische RF-modus sinds de vorige wissel.")
        entity = self.climate(key)
        state = self.hass.states.get(entity) if entity else None
        info = state.attributes.get("mode") if state else None
        if info is not None and (info.get("mode") if isinstance(info, dict) else info) != "follow_schedule":
            raise ControlBlocked("HA meldt een afwijkende zonemodus.")
        await self.send(key, event["target"], duration(event, now))


class RoomsView(HomeAssistantView):
    url = URL
    name = "api:evohome_controller:rooms"
    requires_auth = True

    async def get(self, request):
        return await self.respond(request,False)

    async def post(self, request):
        return await self.respond(request,True)

    async def respond(self,request,write):
        if not request[KEY_HASS_USER].is_admin:
            return self.json({"message":"Beheerder vereist"},status_code=403)
        runtime = self.hass_ref.data.get(DOMAIN)
        if not runtime or runtime.closed:
            return self.json({"message":"Integratie niet geladen"},status_code=503)
        try:
            if write:
                if request.content_type != "application/json":
                    raise ValueError("JSON nodig")
                await runtime.change(await request.json())
            result = self.json(runtime.snapshot(allow_outage=True))
            result.headers["Cache-Control"] = "no-store"
            return result
        except PacketLogUnavailable as exc:
            return self.json({"message": str(exc)}, status_code=503)
        except ValueError as exc:
            return self.json({"message":str(exc)},status_code=400)
        except Exception as exc:
            LOG.warning("Evohome-actie mislukt: %s",type(exc).__name__)
            return self.json({"message":"Opdracht mislukt. Controleer de actuele status."},status_code=503)


async def start(hass,entry):
    rt = Runtime(hass,entry)
    await rt.load()
    if DOMAIN + "_api" not in hass.data:
        await hass.http.async_register_static_paths([
            StaticPathConfig(JS,str(Path(__file__).with_name("panel.js")),False)
        ])
        view = RoomsView()
        view.hass_ref = hass
        hass.http.register_view(view)
        hass.data[DOMAIN + "_api"] = True
    await rt.simulate(None)
    await panel_custom.async_register_panel(hass, PANEL, "evohome-local-panel",
        sidebar_title=text(hass,"Heating","Verwarming"), sidebar_icon="mdi:home-thermometer-outline",
        module_url=JS+"?v=164", require_admin=True)
    try:
        for callback in (rt.simulate, rt.tick):
            rt.timers.append(async_track_time_interval(hass, callback, timedelta(seconds=30)))
    except Exception:
        rt.closed = True
        for cancel in rt.timers:
            cancel()
        rt.heating.stop()
        frontend.async_remove_panel(hass, PANEL)
        raise
    hass.data[DOMAIN] = rt


async def stop(hass):
    rt = hass.data.pop(DOMAIN,None)
    if rt:
        rt.closed = True
        for cancel in rt.timers:
            cancel()
        rt.heating.stop()
        async with rt.lock:
            frontend.async_remove_panel(hass,PANEL)
