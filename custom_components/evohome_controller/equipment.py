"""Per-room window indications and optional HA equipment."""
from homeassistant.helpers import entity_registry as er
from homeassistant.components import websocket_api as ws
import voluptuous as vol
import hashlib,json
from .const import DOMAIN

SLOTS={
    "phase":("Ketelstatus",("bedrijfsfase","ketel_status","boiler_state","boiler_status")),
    "power":("Brandervermogen",("brandervermogen","burner_power")),
    "supply":("Aanvoer",("aanvoertemperatuur","flow_temperature")),
    "return":("Retour",("retourtemperatuur","return_temperature")),
    "pump":("Pompsnelheid",("pompsnelheid","pump_speed"))}

def contacts(rt,rows,points,now):
    settings=rt.settings.get("equipment",{}).get("windows",{})
    result={}
    for z,row in rows.items():
        states={}
        for head,k in rt.site["heads"].items():
            if k!=z:continue
            at,val=points.get("window/"+head,(0,None))
            states[head]=val if 0<=now-at<3600 else None
        for eid in settings.get(z,[]):
            state=rt.hass.states.get(eid)
            states[eid]=None if not state or state.state not in ("on","off") else state.state=="on"
        opened=[k for k,v in states.items() if v is True]
        unknown=[k for k,v in states.items() if v is None]
        row["reported_open"]=bool(opened)
        result[z]=dict(states=states,opened=opened,unknown=unknown)
    return result

def candidates(rt):
    h=rt.hass
    registry=er.async_get(h)
    roles={k:[] for k in SLOTS}
    hints={z:[] for z in rt.site["names"]}
    for state in h.states.async_all():
        eid=state.entity_id
        key=eid.split(".",1)[-1]
        if eid.startswith("sensor."):
            for k,(_,endings) in SLOTS.items():
                if key.endswith(endings) and not any(t in key for t in ("gemiddeld","minimum","maximum","maximale","minimale","instelling")):
                    unit=state.attributes.get("unit_of_measurement")
                    if k=="phase" or (k in ("supply","return") and unit=="°C") or (k in ("pump","power") and unit=="%"):
                        roles[k].append(eid)
        if eid.startswith(("binary_sensor.","input_boolean.")):
            item=registry.async_get(eid)
            if item and item.platform in (DOMAIN,"ramses_cc"):continue
            if state.attributes.get("device_class") in ("window","opening","door") or any(w in key for w in ("raam","window")):
                for z,name in rt.site["names"].items():
                    if name.lower().replace(" ","_") in key:hints[z].append(eid)
    return {k:v[0] for k,v in roles.items() if len(v)==1},hints

def revision(conf):
    return hashlib.sha256(json.dumps(conf,sort_keys=True).encode()).hexdigest()

@ws.websocket_command({vol.Required("type"):"evohome_controller/equipment",
    vol.Optional("revision"):str,vol.Optional("settings"):dict})
@ws.require_admin
@ws.async_response
async def equipment(hass,connection,msg):
    rt=hass.data.get(DOMAIN+"_local")
    if not rt or rt.closed:
        connection.send_error(msg["id"],"unavailable","Controller is niet actief.")
        return
    detected,hints=candidates(rt)
    if "settings" in msg:
        try:
            config=msg["settings"]
            win=config["windows"]
            meters=config["meters"]
            if not isinstance(win,dict) or not isinstance(meters,dict) or win.keys()-rt.site["names"].keys() or meters.keys()-SLOTS.keys():raise ValueError()
            previous=rt.settings.get("equipment",{})
            reg=er.async_get(hass)
            for z,ls in win.items():
                if not isinstance(ls,list) or len(ls)!=len(set(ls)):raise ValueError()
                for eid in ls:
                    if not isinstance(eid,str) or not eid.startswith(("binary_sensor.","input_boolean.")):raise ValueError()
                    item=reg.async_get(eid)
                    if item and item.platform in (DOMAIN,"ramses_cc"):raise ValueError()
                    if not hass.states.get(eid) and eid not in previous.get("windows",{}).get(z,[]):raise ValueError()
            for k,eid in meters.items():
                if not isinstance(eid,str) or (eid and (not eid.startswith(("sensor.","binary_sensor.")) or (not hass.states.get(eid) and previous.get("meters",{}).get(k)!=eid))):raise ValueError()
            async with rt.lock:
                if rt.closed or revision(rt.settings.get("equipment",{}))!=msg.get("revision"):
                    connection.send_error(msg["id"],"conflict","Instellingen zijn gewijzigd. Herlaad eerst.")
                    return
                await rt.demand.save(equipment=dict(windows=win,meters=meters))
            await rt.tick(None)
        except (ValueError,TypeError,KeyError):
            connection.send_error(msg["id"],"invalid","Controleer de gekozen sensoren.")
            return
    conf=rt.settings.get("equipment",{})
    connection.send_result(msg["id"],dict(settings=conf,revision=revision(conf),names=rt.site["names"],
        heads=rt.site["heads"],suggested=detected,hints=hints,slots={k:v[0] for k,v in SLOTS.items()}))
