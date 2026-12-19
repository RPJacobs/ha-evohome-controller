from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from .const import DOMAIN
from .language import display_status
import time

async def async_setup_entry(hass,entry,async_add_entities):
    rt=hass.data[DOMAIN+"_local"]
    async_add_entities([Radio(rt),Radiators(rt,False),Radiators(rt,True)])

class Radio(SwitchEntity):
    _attr_should_poll=False
    _attr_has_entity_name=True
    _attr_translation_key="local_radio"
    _attr_icon="mdi:radio-tower"
    def __init__(self,rt):
        self.rt=rt
        self._attr_device_info=dict(identifiers={(DOMAIN,rt.entry.entry_id)})
        self._attr_unique_id=rt.entry.entry_id+"_local_radio"
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.rt.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda:self.rt.listeners.discard(self.async_write_ha_state))
    @property
    def is_on(self):return self.rt.settings["enabled"]
    @property
    def extra_state_attributes(self):
        return dict(status=display_status(self.rt),regelaar=("Uit" if not self.is_on else "EvoTouch" if self.rt.touch.active else "Home Assistant"),
            lokaal_schema_actief=self.rt.status=="actief",ontbrekende_metingen=[r["name"] for r in self.rt.rooms.values() if r["current"] is None],
                    radio_echo=self.rt.last or None,ketelrelais_direct=False)
    async def set_enabled(self,value):
        rt=self.rt
        async with rt.lock:
            cfg=dict(rt.settings,enabled=value)
            await rt.store.async_save(cfg)
            rt.settings=cfg
            rt.touch.reset_fast(time.time())
            rt.touch.replay.clear()
            rt.sent=None
            rt.due=0
            rt.retry=0
        await rt.tick(None)
        if value and not rt.settings["enabled"]:raise HomeAssistantError(translation_domain=DOMAIN, translation_key="evotouch_is_still_present")
    async def async_turn_on(self,**kwargs):await self.set_enabled(True)
    async def async_turn_off(self,**kwargs):await self.set_enabled(False)


class Radiators(Radio):
    def __init__(self,rt,test):
        super().__init__(rt)
        self.test=test
        self._attr_unique_id=rt.entry.entry_id+("_rad_test" if test else "_rad_demand")
        self._attr_translation_key="rad_test" if test else "rad_demand"
        self._attr_icon="mdi:timer-outline" if test else "mdi:radiator"
    @property
    def is_on(self):
        d=self.rt.demand
        return d.testing if self.test else d.enabled
    @property
    def extra_state_attributes(self):
        d=self.rt.demand
        return dict(status="EvoTouch regelt" if self.rt.touch.active else d.status,laatste_opdracht_pct=None if self.rt.touch.active else d.last,
            vraag_per_knop=d.active,relais=self.rt.site.get("relay"),
            nulmelding_nodig=d.pending,proef_resterend_s=max(0,round(d.until-time.monotonic())))
    async def set_enabled(self,value):
        await self.rt.demand.set_mode(value,self.test)
