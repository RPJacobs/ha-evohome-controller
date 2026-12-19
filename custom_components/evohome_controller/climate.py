"""Eight local thermostats, with schedule or timed manual selection."""
from datetime import datetime
from homeassistant.components.climate import ClimateEntity,ClimateEntityFeature,HVACMode
from homeassistant.const import UnitOfTemperature,ATTR_TEMPERATURE
from homeassistant.exceptions import HomeAssistantError
from .const import DOMAIN
from .language import display_status


async def async_setup_entry(hass,entry,async_add_entities):
    rt=hass.data[DOMAIN+"_local"]
    async_add_entities([Zone(rt,z) for z in sorted(rt.site["names"])])

class Zone(ClimateEntity):
    _attr_should_poll=False
    _attr_translation_key="zone"
    _attr_native_temperature_unit=UnitOfTemperature.CELSIUS
    _attr_target_temperature_step=.5
    _attr_min_temp=5
    _attr_max_temp=22
    _attr_hvac_mode=HVACMode.HEAT
    _attr_hvac_modes=[HVACMode.HEAT]
    _attr_preset_modes=["Schema","Tijdelijk"]
    _attr_supported_features=ClimateEntityFeature.TARGET_TEMPERATURE|ClimateEntityFeature.PRESET_MODE
    def __init__(self,rt,z):
        self.rt,self.z=rt,z
        self._attr_device_info=dict(identifiers={(DOMAIN,rt.entry.entry_id)})
        self._attr_name="Evohome "+rt.site["names"][z]
        self._attr_unique_id=rt.entry.entry_id+"_zone_"+z
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.rt.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda:self.rt.listeners.discard(self.async_write_ha_state))
    @property
    def room(self):
        touch=getattr(self.rt,"touch",None)
        return touch.display_room(self.z) if touch and touch.active else self.rt.rooms.get(self.z,{})
    @property
    def native_current_temperature(self):return self.room.get("current")
    @property
    def native_target_temperature(self):return self.room.get("target")
    @property
    def preset_mode(self):
        if getattr(getattr(self.rt,"touch",None),"active",False):
            mode=self.room.get("touch_mode")
            return (mode if mode in ("Schema","Permanent") else "Tijdelijk" if mode else None)
        return "Tijdelijk" if self.room.get("manual") else "Schema"
    @property
    def available(self):return bool(self.room) and not self.rt.closed and self.rt.status in ("actief","EvoTouch regelt")
    @property
    def extra_state_attributes(self):
        r=self.room
        def stamp(t):
            return datetime.fromtimestamp(t).astimezone().isoformat() if t else None
        heads=sorted(h for h,z in self.rt.site["heads"].items() if z==self.z)
        requests={h:self.rt.demand.active[h] for h in heads if h in self.rt.demand.active}
        values={h:x[1] for h,x in r.get("samples",{}).items()}
        extra={}
        touch=getattr(self.rt,"touch",None)
        if touch and touch.active:
            pending=touch.pending.get(self.z)
            extra.update(wacht_op_evotouch=r.get("preview",[]),regelaar="EvoTouch",laatste_evotouch=stamp(touch.last),
                evotouch_modus=r.get("touch_mode"),doel_ontvangen=stamp(r.get("reported_at")),
                wijziging_in_afwachting=bool(pending),aangevraagd=pending[1] if pending else None,
                systeemmodus=touch.system)
        else:extra["regelaar"]="Home Assistant"
        win=getattr(self.rt,"windows",{}).get(self.z,{})
        extra.update(raam_bronnen=win.get("states",{}),open_bronnen=win.get("opened",[]),onbekende_bronnen=win.get("unknown",[]))
        if heads and not (touch and touch.active):
            extra.update(warmtevraag_pct=0 if r.get("window") else max(requests.values(),default=None),warmtevraag_per_knop=requests)
        if r.get("multiple"):
            extra.update(temperaturen_per_knop=values,metingen_per_knop={h:stamp(x[0]) for h,x in r["samples"].items()},
                aantal_metingen=len(values),knoppen_zonder_meting=[h for h in heads if h not in values])
        return dict(zone=self.z,**extra,bron=r.get("source"),meting=stamp(r.get("measured_at")),
                    programma=r.get("scheduled"),tot=stamp(r.get("until")),
                    raam_open=r.get("window"),zender=display_status(self.rt),
                    laatste_radio_echo=None if touch and touch.active else stamp(self.rt.last),direct_ketelcommando=False)
    async def async_set_temperature(self,**kwargs):
        if ATTR_TEMPERATURE not in kwargs:raise HomeAssistantError(translation_domain=DOMAIN, translation_key="temperature_missing")
        await self.rt.change(self.z,kwargs[ATTR_TEMPERATURE])
    async def async_set_preset_mode(self,preset_mode):
        if preset_mode=="Schema":await self.rt.change(self.z,None)
        elif preset_mode=="Tijdelijk":await self.rt.change(self.z,self.native_target_temperature)
        else:raise HomeAssistantError(translation_domain=DOMAIN, translation_key="unknown_schedule")
    async def async_set_hvac_mode(self,hvac_mode):
        if hvac_mode!=HVACMode.HEAT:raise HomeAssistantError(translation_domain=DOMAIN, translation_key="only_heating_is_supported")
