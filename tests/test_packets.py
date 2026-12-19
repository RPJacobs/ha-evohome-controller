"""Synthetic frames only. Reuse the isolated module loader with mocked HA and MQTT."""
from unittest import TestCase
from test_touch_transfer import CTL, SITE, NOW, demand, zones


class Packets(TestCase):
    def test_batch_omits_missing_sample_but_keeps_target(self):
        rooms = {"01": dict(target=16, current=None), "00": dict(target=20, current=19.5)}
        prefix = f" I --- {CTL} --:------ {CTL} "
        self.assertEqual(zones.frames(rooms, SITE), [
            prefix + "1F09 003 FF073F",
            prefix + "2309 006 0007D0010640",
            prefix + "30C9 003 00079E",
        ])
        rooms["01"]["target"] = 22.5
        with self.assertRaises(ValueError):
            zones.frames(rooms, SITE)

    def test_demand_boundaries(self):
        self.assertTrue(demand.packet(CTL, 50).endswith("0008 002 FC64"))
        for bad in (-1, 101, float("nan"), True):
            with self.assertRaises(ValueError):
                demand.packet(CTL, bad)

    def test_head_freshness_and_window(self):
        head = "04:900011"
        site = dict(SITE, heads={head: "01"})
        room = dict(window=False, current=18, target=20, manual=False)
        def calculate(age):
            return demand.calculate(site, {"01": room}, {"demand/"+head: (NOW-age, 50)}, NOW)
        self.assertEqual(calculate(1199), {head: 50})
        self.assertFalse(calculate(1200))
        room["window"] = True
        self.assertFalse(calculate(1))
        room.update(window=False, current=20)
        self.assertFalse(calculate(1))
