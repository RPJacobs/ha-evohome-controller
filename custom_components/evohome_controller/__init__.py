"""Local Evohome RF observation."""
from datetime import timedelta
import logging
from time import time

from homeassistant.const import Platform
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .reader import read_log
from .local_runtime import Local

PLATFORMS = [Platform.SENSOR,Platform.BINARY_SENSOR,Platform.CLIMATE,Platform.SWITCH]


async def async_setup_entry(hass, entry):
    from homeassistant.exceptions import ConfigEntryNotReady
    entries=hass.config_entries.async_entries("ramses_cc")
    if not any(e.state.value=="loaded" and e.entry_id==entry.data.get("ram_entry",e.entry_id) for e in entries):
        raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="ramses_cc_is_not_loaded")
    if "names" not in entry.data:
        raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="legacy_configuration_without_zones_set_up_this_integration_again")
    directory=hass.config.path(entry.data["directory"])
    devices={k:entry.data.get(k) for k in ("controller","floor","relay")}

    async def update():
        try:
            return await hass.async_add_executor_job(
                read_log, directory, devices, time()
            )
        except OSError as err:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="cannot_read_the_ramses_log") from err

    coordinator = DataUpdateCoordinator(
        hass, logging.getLogger(__name__), name=DOMAIN, config_entry=entry,
        update_method=update, update_interval=timedelta(seconds=30),
        always_update=False,
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    local=Local(hass,entry)
    await local.load()
    try:
        from . import week_ui
        await week_ui.setup(hass)
    except Exception:
        logging.getLogger(__name__).exception("Weekeditor laden mislukt")
    hass.data[DOMAIN+"_local"]=local
    entry.async_on_unload(local.stop)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    try:
        from .auto_dashboard import register
        register(hass,entry)
    except Exception:
        logging.getLogger(__name__).exception("Evohome dashboard laden mislukt")
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await hass.data[DOMAIN+"_local"].demand.shutdown()
    hass.data.pop(DOMAIN+"_local",None)
    return True


async def async_remove_entry(hass, entry):
    from homeassistant.helpers.storage import Store
    await Store(hass, 1, DOMAIN + "." + entry.entry_id).async_remove()
    await Store(hass, 1, DOMAIN + ".local_control").async_remove()
