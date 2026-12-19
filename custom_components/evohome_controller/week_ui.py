"""Admin-only schedule editor, using the same store as the options flow."""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
import logging
import voluptuous as vol
from homeassistant.components import websocket_api as ws, panel_custom
from homeassistant.components.http import StaticPathConfig
from .const import DOMAIN
from .planner import validate

URL="/evohome_controller_assets/week.js"
KEY=DOMAIN+"_local"

def snapshot(doc):
    plans=doc["plans"]
    revision=hashlib.sha256(json.dumps(plans,sort_keys=True).encode()).hexdigest()
    return dict(revision=revision,plans=plans)

def prepare(base,revision,changes):
    if snapshot(base)["revision"]!=revision:
        raise ValueError("Het schema is elders gewijzigd. Herlaad eerst de pagina.")
    doc=deepcopy(base)
    if not changes or changes.keys()-doc["plans"].keys():raise ValueError("Ongeldige kamer.")
    for zone,items in changes.items():
        clean=validate(items)
        if any(p["target"]>22 for p in clean):raise ValueError("Kies 5 tot 22 °C.")
        if any(not 1<=sum(p["day"]==i for p in clean)<=8 for i in range(7)):
            raise ValueError("Gebruik één tot acht schakelmomenten per dag.")
        doc["plans"][zone]["points"]=clean
    return doc

@ws.websocket_command({vol.Required("type"):"evohome_controller/week",
                       vol.Optional("revision"):str,vol.Optional("changes"):dict})
@ws.require_admin
@ws.async_response
async def week(hass,connection,msg):
    rt=hass.data.get(KEY)
    if not rt or rt.closed:
        connection.send_error(msg["id"],"unavailable","Controller is niet actief.")
        return
    base=rt.settings["week"]
    if "changes" in msg:
        try:
            doc=prepare(base,msg.get("revision"),msg["changes"])
            if not await rt.save_week(base,doc,list(msg["changes"])):
                raise ValueError("Gelijktijdige wijziging. Herlaad eerst de pagina.")
        except (ValueError,TypeError,KeyError) as err:
            connection.send_error(msg["id"],"invalid",str(err))
            return
    connection.send_result(msg["id"],snapshot(rt.settings["week"]))

@ws.websocket_command({vol.Required("type"):"evohome_controller/sensor",
                       vol.Optional("sensor"):str,vol.Optional("previous"):str})
@ws.require_admin
@ws.async_response
async def sensor(hass,connection,msg):
    rt=hass.data.get(KEY)
    if not rt or rt.closed:
        connection.send_error(msg["id"],"unavailable","Controller is niet actief.")
        return
    z=rt.site["replacement"]
    current=rt.site["sensors"][z]
    if "sensor" in msg:
        eid=msg["sensor"]
        state=hass.states.get(eid)
        try:
            ok=(state is not None and eid.startswith("sensor.") and state.attributes.get("device_class")=="temperature"
                and state.attributes.get("unit_of_measurement")=="°C" and -5<=float(state.state)<=40)
        except (TypeError,ValueError):
            ok=False
        if not ok or msg.get("previous")!=current:
            connection.send_error(msg["id"],"invalid","Controleer de actuele temperatuur en herlaad de pagina.")
            return
        await rt.change_sensor(eid)
        current=eid
    connection.send_result(msg["id"],dict(zone=rt.site["names"][z],sensor=current))

async def setup(hass):
    if hass.data.get(DOMAIN+"_week_ui"):return
    await hass.http.async_register_static_paths([StaticPathConfig(URL,str(Path(__file__).with_name("week.js")),False)])
    ws.async_register_command(hass,week)
    ws.async_register_command(hass,sensor)
    from .equipment import equipment
    ws.async_register_command(hass,equipment)
    await panel_custom.async_register_panel(hass,"evohome-schema","evohome-controller-week",
        sidebar_title=None,sidebar_icon="mdi:calendar-clock",
        module_url=URL+"?v=160",require_admin=True)
    hass.data[DOMAIN+"_week_ui"]=True
