"""Offline checks for HA translations, selector values and dashboard identities."""
import ast
import importlib
import json
from pathlib import Path
import re
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "evohome_controller"
pkg = ModuleType("language_test_package")
pkg.__path__ = [str(ROOT)]


class Flow:
    def __init_subclass__(cls, **kwargs):
        pass


registry = NS(async_get_entity_id=lambda kind, domain, uid: f"{kind}.{uid}")
selector = NS(SelectSelector=lambda cfg: cfg, SelectSelectorConfig=NS,
              SelectSelectorMode=NS(DROPDOWN="dropdown"))
with patch.dict(sys.modules, {
    pkg.__name__: pkg,
    pkg.__name__ + ".week_ui": NS(URL="/week.js"),
    "voluptuous": Mock(),
    "homeassistant": NS(config_entries=NS(ConfigFlow=Flow, OptionsFlow=Flow)),
    "homeassistant.core": NS(callback=lambda f: f),
    "homeassistant.helpers": NS(selector=selector, entity_registry=NS(async_get=lambda h: registry)),
    "homeassistant.helpers.json": Mock(),
    "homeassistant.components": Mock(),
    "homeassistant.components.lovelace.const": Mock(),
    "homeassistant.components.lovelace.dashboard": NS(LovelaceConfig=object),
}):
    flow = importlib.import_module(pkg.__name__ + ".config_flow")
    dashboard = importlib.import_module(pkg.__name__ + ".auto_dashboard")
    language = importlib.import_module(pkg.__name__ + ".language")


def structure(data):
    if isinstance(data, dict):
        return {key: structure(value) for key, value in data.items()}
    return sorted(re.findall(r"{[^}]+}", data))


class LanguageTests(unittest.IsolatedAsyncioTestCase):
    def test_resources(self):
        en, nl = [json.loads((ROOT / "translations" / f"{lang}.json").read_text())
                  for lang in ("en", "nl")]
        self.assertEqual(en, json.loads((ROOT / "strings.json").read_text()))
        self.assertEqual(structure(en), structure(nl))
        self.assertEqual(en["entity"]["sensor"]["status"]["state"]["actief"], "Active")
        self.assertEqual(en["entity"]["climate"]["zone"]["state_attributes"]
                         ["preset_mode"]["state"]["Schema"], "Schedule")
        keys = {node.value.value for path in ROOT.glob("*.py")
                for node in ast.walk(ast.parse(path.read_text()))
                if isinstance(node, ast.keyword) and node.arg == "translation_key"
                and isinstance(node.value, ast.Constant) and node.value.value != "weekday"}
        self.assertEqual(keys, set(en["exceptions"]))
        for multiple in (True, False):
            cfg = flow.day_selector(multiple)
            self.assertEqual(cfg.multiple, multiple)
            for resource in (en, nl):
                self.assertEqual(cfg.options, list(resource["selector"][cfg.translation_key]["options"]))

    async def test_dashboard_and_weekdays(self):
        for lang in ("en", "nl", "nl-BE", "fr", None):
            nl = lang in ("nl", "nl-BE")
            hass = NS(config=NS(language=lang))
            self.assertEqual(flow.weekdays(hass)[0], "Maandag" if nl else "Monday")
            rt = NS(hass=hass, status="gepauzeerd: ValueError")
            self.assertEqual(language.display_status(rt), ("Gepauzeerd" if nl else "Paused") + ": ValueError")
            dash = dashboard.Rooms()
            dash.hass = hass
            dash.entry = NS(entry_id="demo", data={"names": {"00": "Dag"}})
            views = (await dash.async_load())["views"]
            self.assertEqual([v["path"] for v in views], ["kamers", "weekschema", "instellingen"])
            self.assertEqual([v["title"] for v in views],
                             ["Kamers", "Weekschema", "Instellingen"] if nl
                             else ["Rooms", "Weekly schedule", "Settings"])
            tile = views[0]["sections"][0]["cards"][0]
            self.assertEqual(tile["name"], "Dag")
            self.assertEqual(tile["entity"], "climate.demo_zone_00")
            self.assertEqual(tile["features"][1]["preset_modes"], ["Schema", "Tijdelijk"])


if __name__ == "__main__":
    unittest.main()
