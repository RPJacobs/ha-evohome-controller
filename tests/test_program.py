from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"custom_components"/"evohome_controller"))
from planner import validate, evaluate, decision, duration
from observations import decode

TZ=ZoneInfo("Europe/Amsterdam")
IDS={"controller":"01:900001","floor":"02:900011","relay":"13:900012"}
NOW=datetime(2026,12,16,17,0,tzinfo=TZ)
P=[{"day":2,"time":"17:00","target":20},{"day":2,"time":"22:00","target":15}]


class ScheduleTest(unittest.TestCase):
    def test_week_boundary(self):
        self.assertEqual(evaluate(P,NOW)["target"],20)
        self.assertEqual(evaluate(P,NOW.replace(day=14))["target"],15)
        self.assertEqual(duration(evaluate(P,NOW),NOW),300)

    def test_reject(self):
        for p in ([],P+P,[dict(P[0],target=42)],[dict(P[0],target=True)],
                  [dict(P[0],time="25:00")], [P[0],dict(P[1],time="17:04")]):
            with self.assertRaises(ValueError):
                validate(p)

    def test_no_replay(self):
        room={"temp":17,"target":15}
        plan={"points":P}
        self.assertNotIn("due",decision(room,plan,NOW))
        plan["active"]=True
        self.assertIn("due",decision(room,plan,NOW))
        self.assertNotIn("due",decision(room,plan,NOW.replace(minute=2)))
        self.assertNotIn("due",decision(room,{**plan,"sent":NOW.timestamp()},NOW))
        self.assertNotIn("due",decision(room,{**plan,"since":NOW.timestamp()+1},NOW))
        self.assertNotIn("due",decision(room,{**plan,"since":NOW.timestamp()},NOW))

    def test_dst(self):
        p=[{"day":6,"time":"02:30","target":19},{"day":6,"time":"08:00","target":16}]
        self.assertEqual(evaluate(p,datetime(2026,3,29,3,45,tzinfo=TZ))["target"],16)
        n=datetime(2026,10,25,2,30,tzinfo=TZ,fold=1)
        self.assertNotIn("due",decision({},dict(points=p,active=True),n))

    def test_only_weekly_point_skips_spring_gap(self):
        points = [{"day": 6, "time": "02:30", "target": 19}]
        for date in (datetime(2026, 3, 23, tzinfo=TZ), datetime(2026, 4, 1, tzinfo=TZ)):
            event = evaluate(points, date)
            self.assertEqual(datetime.fromtimestamp(event["start"], TZ).day, 22)
            self.assertEqual(datetime.fromtimestamp(event["next"], TZ).day, 5)

    def test_no_temp(self):
        self.assertIsNone(decision({}, {}, NOW)["calls"])


class RfTest(unittest.TestCase):
    def test_matching(self):
        def line(k,code,data,ago,peer=None):
            src=IDS.get(k,k)
            stamp=datetime.fromtimestamp(NOW.timestamp()-ago,timezone.utc).isoformat()
            return f"{stamp} -28 I --- {src} --:------ {peer or src} {code} {len(data)//2:03} {data}"
        rows=[line("controller","2309","0007D00105DC",10),
              line("controller","30C9","000760017FFF",9),
              line("04:900004","3150","0164",8,IDS["controller"]),
              line("04:900005","3150","01C8",7,"01:900013"),
              line("relay","3EF0","0000FF",6),line("floor","0008","FCC8",5),
              line("relay","3EF0","00C8FF",4),line("relay","3EF0","00C8FF",3)]
        data=decode(rows,IDS,NOW.timestamp())
        self.assertEqual(data["rooms"]["00"]["target"],20)
        self.assertEqual(data["rooms"]["00"]["temp"],18.88)
        self.assertIsNone(data["rooms"]["01"]["temp"])
        self.assertEqual(data["rooms"]["01"]["heads"],{"04:900004":50})
        self.assertEqual(len(data["changes"]),1)
        self.assertEqual(data["changes"][0]["matches"],["HCE80"])
        self.assertIsNone(decode(rows,IDS,NOW.timestamp()+1300)["rooms"]["00"]["target"])
