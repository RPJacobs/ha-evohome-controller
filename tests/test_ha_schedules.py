"""Run with python3 -B tests/test_ha_schedules.py without booting HA."""
import unittest
import sys
import types
from pathlib import Path
from types import SimpleNamespace as NS

pkg = types.ModuleType("schedule_test_package")
pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "evohome_controller")]
sys.modules[pkg.__name__] = pkg
from schedule_test_package import topology as t

class ScheduleTests(unittest.TestCase):
    def setUp(self):
        opts = dict(mqtt_use_ha=True,mqtt_hgi_id="18:900002",mqtt_topic="test",
            packet_log=dict(packet_log_path="/tmp"),schema={
            "01:900001":dict(_owner="me",zones={"02":dict(_name="A",sensor="01:900001"),
                "08":dict(_name="B",sensor="22:900006",actuators=["04:900009"])}),
            "01:900010":dict(_owner="other",zones={"00":{}})})
        entry = NS(data={},options=opts,state=NS(value="loaded"),entry_id="test")
        site, = t.choices(NS(config_entries=NS(async_entries=lambda _: [entry]))).values()
        self.assertEqual(site["heads"],{"04:900009":"08"})
        self.assertIsNone(site["sensors"]["02"])
        self.doc=t.fresh(site,"Europe/Amsterdam")

    def test_defaults(self):
        for room in self.doc["plans"].values():
            self.assertEqual(room["points"],[dict(day=i,time="00:00",target=5) for i in range(7)])

    def test_copy(self):
        changed=t.edit(self.doc,"02",0,[dict(time="07:00",target=19)],(1,2))
        copied=t.copy_week(changed,"02",["08"])
        dest=copied["plans"]["08"]
        self.assertEqual(dest["name"],"B")
        self.assertEqual([x["target"] for x in dest["points"]],[19]*3+[5]*4)
        dest["points"][0]["target"]=22
        self.assertEqual(copied["plans"]["02"]["points"][0]["target"],19)
        self.assertEqual(self.doc["plans"]["02"]["points"][0]["target"],5)

    def test_invalid(self):
        for pts in ([],[dict(time="25:00",target=10)],[dict(time="12:30",target=22.5)],
                    [dict(time="18:30",target=10)]*2):
            with self.assertRaises(ValueError):
                t.edit(self.doc,"02",2,pts)

if __name__=="__main__":
    unittest.main()
