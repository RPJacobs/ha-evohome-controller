"""Measured RF values only."""
from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .language import display_status

UNITS = {
    "controller": "%", "floor": "%", "relay": "%",
    "floor_starts": None, "relay_starts": None,
    "floor_interval": "s", "relay_duration": "s", "last_seen": None,
}


async def async_setup_entry(hass, entry, async_add_entities):
    rt=hass.data[DOMAIN+"_local"]
    extra=[Detail(rt,"master"),Detail(rt,"status"),Detail(rt,"schedule"),Detail(rt,"sent","%")]
    extra.extend(Detail(rt,"request_"+z,"%",rt.site["names"][z]) for z in sorted(set(rt.site["heads"].values())))
    async_add_entities(extra)
    async_add_entities(Observation(entry, key) for key in UNITS)


class Observation(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry, key):
        super().__init__(entry.runtime_data)
        self._key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_native_unit_of_measurement = UNITS[key]
        if key == "last_seen":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Evohome RF",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self):
        value = self.coordinator.data[self._key]
        if self._key == "last_seen" and value is not None:
            return datetime.fromtimestamp(value, tz=timezone.utc)
        return value


class Detail(SensorEntity):
    _attr_should_poll=False
    _attr_has_entity_name=True
    def __init__(self,rt,key,unit=None,zone=None):
        self.rt,self.key=rt,key
        self._attr_translation_key="request" if zone is not None else key
        if zone is not None:self._attr_translation_placeholders={"zone":zone}
        self._attr_unique_id=rt.entry.entry_id+"_"+key
        self._attr_device_info=dict(identifiers={(DOMAIN,rt.entry.entry_id)})
        self._attr_native_unit_of_measurement=unit
        self._attr_icon="mdi:thermostat" if not unit else "mdi:radiator"
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.rt.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda:self.rt.listeners.discard(self.async_write_ha_state))
    @property
    def native_value(self):
        rt=self.rt
        if self.key=="master":
            if not rt.settings["enabled"]:return "Uit"
            if rt.touch.active:return "EvoTouch"
            return "Home Assistant" if rt.status=="actief" else "Wachten"
        if self.key=="status":return display_status(rt)
        if self.key=="sent":return None if rt.touch.active else rt.demand.last
        if self.key=="schedule":return "EvoTouch" if rt.touch.active else "HA" if rt.status=="actief" else "Gepauzeerd"
        if self.key.startswith("request_"):
            z=self.key[-2:]
            if rt.touch.active:return None
            if rt.rooms.get(z,{}).get("window"):return 0
            return max((v for h,v in rt.demand.active.items() if rt.site["heads"].get(h)==z),default=None)
    @property
    def extra_state_attributes(self):
        if self.key=="status":
            return dict(controleverzoeken=len(self.rt.touch.probes),radio_echo=self.rt.last or None,laatste_evotouch=self.rt.touch.last or None,
                ontbrekende_metingen=[r["name"] for r in self.rt.rooms.values() if r["current"] is None])
        if self.key=="sent":return dict(status=self.rt.demand.status,vraag_per_knop=self.rt.demand.active)
        return {}
