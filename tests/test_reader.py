import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "evohome_controller"))
from reader import analyze, read_log
from observations import decode

IDS = dict(floor="02:900014", controller="01:900010", relay="13:900012")
NOW = 1800000000


def msg(kind, age, raw):
    stamp = datetime.fromtimestamp(NOW - age, timezone.utc).isoformat()
    src = IDS[kind]
    data = f"3EF0 003 00{raw}FF" if kind == "relay" else f"0008 002 FC{raw}"
    return f"{stamp} -39 I --- {src} --:------ {src} {data}\n"


class ReaderTests(unittest.TestCase):
    def test_conflict_cannot_create_a_start_or_complete_a_duration(self):
        rows = [msg("relay", 300, "00"), msg("relay", 200, "C8"),
                msg("relay", 200, "00"), msg("relay", 100, "00")]
        for series in (rows, rows[::-1], rows + rows):
            data = analyze(series, IDS, NOW)
            self.assertEqual(data["relay_starts"], 0)
            self.assertIsNone(data["relay_duration"])
            self.assertEqual(decode(series, IDS, NOW)["changes"], [])
        broken = [msg("relay", 300, "00"), msg("relay", 200, "C8"),
                  msg("relay", 150, "FF"), msg("relay", 100, "00")]
        self.assertIsNone(analyze(broken, IDS, NOW)["relay_duration"])
        self.assertEqual([x["on"] for x in decode(broken, IDS, NOW)["changes"]], [True])

    def test_archive_overlap_and_ambiguous_request(self):
        rows = [msg("relay", 300, "00"), msg("relay", 200, "C8"),
                msg("relay", 100, "00"), msg("floor", 200, "C8"),
                msg("controller", 201, "C8"), msg("controller", 200, "FF")]
        for series in (rows, rows[::-1], rows + rows):
            data = analyze(series, IDS, NOW)
            self.assertEqual(data["relay_starts"], 1)
            self.assertEqual(data["relay_duration"], 100)
            self.assertIsNone(data["controller"])
            changes = decode(series, IDS, NOW)["changes"]
            self.assertEqual([x["matches"] for x in changes], [["HCE80"], []])

    def test_pulses(self):
        rows = [msg("floor", a, r) for a, r in (
            (900,"00"), (800,"C8"), (790,"C8"), (620,"00"), (80,"C8"))]
        data = analyze(rows, IDS, NOW)
        self.assertEqual(data["floor_starts"], 2)
        self.assertEqual(data["floor_interval"], 720)
        self.assertEqual(data["floor"], 100)
        self.assertIsNone(data["controller"])

    def test_first_on_and_gap(self):
        data = analyze([msg("relay", 2000, "C8"), msg("relay", 1900, "00"),
                        msg("relay", 100, "C8")], IDS, NOW)
        self.assertEqual(data["relay_starts"], 0)
        self.assertIsNone(data["relay_duration"])

    def test_invalid_or_stale(self):
        m = msg("floor", 10, "C8")
        rows = ["bad", m.replace("-39", "..."), m.replace(" I ", " RQ "),
                m.replace("02:900014","02:900015"), msg("floor", 1300, "C8"),
                msg("floor", 4, "FF"), msg("floor", -1, "C8")]
        self.assertIsNone(analyze(rows, IDS, NOW)["floor"])

    def test_rotation(self):
        with TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as root:
            p = Path(root) / "packet_log.log"
            with self.assertRaises(FileNotFoundError):
                read_log(root, IDS, NOW)
            Path(str(p)+".2026-12-15").write_text(msg("relay", 300, "00")+msg("relay", 190, "C8"))
            p.write_text(msg("relay", 10, "00")+msg("controller", 5, "64")+msg("relay", 1, "C8").strip())
            data = read_log(root, IDS, NOW)
            self.assertEqual(data["relay_duration"], 180)
            self.assertEqual(data["relay_starts"], 1)
            self.assertEqual(data["controller"], 50)
            self.assertEqual(data["relay"], 0)


if __name__ == "__main__":
    unittest.main()
