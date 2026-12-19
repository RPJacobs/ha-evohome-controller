"""Provide a managed two-view dashboard when this path is free."""
from homeassistant.components import frontend
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceConfig
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.json import cached_json_fragment
from .const import DOMAIN
from .language import text
from .week_ui import URL

PATH="evohome-lokaal"
TITLE="Evohome Controller"

class Rooms(LovelaceConfig):
    @property
    def mode(self):
        return "yaml"

    async def async_get_info(self):
        return dict(mode=self.mode,views=3)

    async def async_json(self,force=False):
        return cached_json_fragment(await self.async_load(force))

    async def async_load(self,force=False):
        tr=lambda en,nl: text(self.hass,en,nl)
        registry=er.async_get(self.hass)
        def lookup(kind,key):
            return registry.async_get_entity_id(kind,DOMAIN,self.entry.entry_id+"_"+key)
        groups=[dict(type="grid",cards=[]) for _ in range(2)]
        names=list(sorted(self.entry.data["names"].items()))
        for i,(z,name) in enumerate(names):
            eid=lookup("climate","zone_"+z)
            if not eid:continue
            groups[int(i>=(len(names)+1)//2)]["cards"].append(dict(
                type="tile",entity=eid,name=name,grid_options={"columns":12},
                state_content=["current_temperature","preset_mode"],
                features=[dict(type="target-temperature"),dict(type="climate-preset-modes",
                    style="dropdown",preset_modes=["Schema","Tijdelijk"])]))
        rows=[]
        for kind,key,title in (("sensor","floor",tr("Manifold heat demand","Warmtevraag verdeler")),("sensor","relay",tr("Boiler relay","Ketelrelais")),
                                ("switch","local_radio",tr("Local transmitter","Lokale zender")),("switch","rad_demand",tr("Forward radiator demand","Radiatorvraag doorgeven"))):
            eid=lookup(kind,key)
            if not eid:continue
            if key=="rad_demand":
                rows.append(dict(type="attribute",entity=eid,attribute="laatste_opdracht_pct",name=tr("Radiator demand sent (%)","Radiatorvraag verzonden (%)")))
            rows.append(dict(entity=eid,name=title))
        master=lookup("switch","local_radio")
        if master:rows.insert(0,dict(type="attribute",entity=master,attribute="regelaar",name=tr("Controller","Regelaar")))
        groups[-1]["cards"].append(dict(type="entities",title=tr("Heating control","Regeling"),entities=rows,show_header_toggle=False))
        groups[-1]["cards"].append(dict(type="custom:evohome-controller-extras"))
        return dict(title=TITLE,views=[
            dict(title=tr("Rooms","Kamers"),path="kamers",type="sections",max_columns=2,sections=groups),
            dict(title=tr("Weekly schedule","Weekschema"),path="weekschema",type="panel",cards=[{"type":"custom:evohome-controller-week"}]),
            dict(title=tr("Settings","Instellingen"),path="instellingen",type="panel",cards=[{"type":"custom:evohome-controller-settings"}])])

def register(hass,entry):
    ll=hass.data.get(LOVELACE_DATA)
    if not ll or PATH in ll.dashboards or frontend.async_panel_exists(hass,PATH):return
    dash=Rooms(hass,PATH,dict(title=TITLE,show_in_sidebar=True,require_admin=False,icon="mdi:home-thermometer-outline"))
    dash.entry=entry
    url=URL+"?v=164"
    frontend.add_extra_js_url(hass,url)
    frontend.async_register_built_in_panel(hass,"lovelace",frontend_url_path=PATH,
        sidebar_title=TITLE,sidebar_icon="mdi:home-thermometer-outline",config={"mode":dash.mode})
    ll.dashboards[PATH]=dash
    def remove():
        if ll.dashboards.get(PATH) is dash:
            ll.dashboards.pop(PATH)
            frontend.async_remove_panel(hass,PATH)
            frontend.remove_extra_js_url(hass,url)
    from homeassistant.core import callback
    entry.async_on_unload(callback(remove))
