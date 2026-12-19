"""An open contact or HR92 request pauses its own zone."""
from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from .const import DOMAIN

async def async_setup_entry(hass,entry,async_add_entities):
    rt=hass.data[DOMAIN+"_local"]
    async_add_entities([Window(rt,z) for z in rt.site["names"]])

class Window(BinarySensorEntity):
    _attr_should_poll=False
    _attr_has_entity_name=True
    _attr_device_class=BinarySensorDeviceClass.WINDOW
    def __init__(self,rt,z):
        self.rt,self.z=rt,z
        self._attr_translation_key="window"
        self._attr_translation_placeholders={"zone":rt.site["names"][z]}
        self._attr_unique_id=rt.entry.entry_id+"_window_"+z
        self._attr_device_info=dict(identifiers={(DOMAIN,rt.entry.entry_id)})
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.rt.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda:self.rt.listeners.discard(self.async_write_ha_state))
    @property
    def data(self):return self.rt.windows.get(self.z,{})
    @property
    def is_on(self):
        if self.data.get("opened"):return True
        if not self.data.get("states") or self.data.get("unknown"):return None
        return False
    @property
    def extra_state_attributes(self):
        return dict(bronnen=self.data.get("states",{}),open_bronnen=self.data.get("opened",[]),
            onbekende_bronnen=self.data.get("unknown",[]),lokaal_gepauzeerd=bool(self.is_on and self.rt.status=="actief"))
