"""Offline role changes using synthetic controller frames and in-memory storage."""
import contextlib
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
import os
import zoneinfo
import importlib
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace as NS, ModuleType
import unittest
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[1]
package = ModuleType("isolated_touch")
package.__path__ = [str(ROOT / "custom_components" / "evohome_controller")]
mqtt = NS(async_publish=AsyncMock())
registry = Mock()
with patch.dict(sys.modules, {
    package.__name__: package,
    "homeassistant.components": NS(mqtt=mqtt,websocket_api=Mock()),
    "homeassistant.const": Mock(),
    "homeassistant.helpers.event": Mock(),
    "homeassistant.helpers.storage": Mock(),
    "voluptuous": Mock(),
    "homeassistant.helpers": NS(entity_registry=registry),
    "homeassistant.exceptions": NS(HomeAssistantError=RuntimeError),
}):
    follower = importlib.import_module("isolated_touch.follower")
    zones = importlib.import_module("isolated_touch.local_zones")
    handover = importlib.import_module("isolated_touch.handover")
    runtime = importlib.import_module("isolated_touch.local_runtime")
    demand = importlib.import_module("isolated_touch.radiator_demand")

NOW = 1800000000  # 08:00 UTC
CTL = "01:900001"
NAMES = {"00":"A", "01":"B"}
SITE = dict(controller=CTL, names=NAMES, topic="test/18:900002", ram_entry="test",
            sensors=NAMES, replacement="00", heads={})
WEEK = dict(controller=CTL, timezone="UTC", plans={
    z:dict(name=name, points=[dict(day=d,time=hour,target=16) for d in range(7)])
    for (z,name),hour in zip(NAMES.items(),["14:00","16:00"])})


def add(points, at, payload, verb="I", code="2349"):
    dst = "--:------ "+CTL if verb=="I" else "18:900002 --:------"
    follower.record(points, f"t -41 {verb} --- {CTL} {dst} {code} {len(payload)//2:03} {payload}".split(),at)


class Transfer(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        modules=patch.dict(sys.modules,{"isolated_touch":package,"isolated_touch.local_zones":zones})
        modules.start()
        self.addCleanup(modules.stop)
        mqtt.async_publish.reset_mock()
        self.rt = rt = NS(settings=dict(enabled=True, manual={"01":dict(target=22)}, week=WEEK),
                          hass=NS(config=NS(time_zone="UTC"),services=NS(async_call=AsyncMock())),
                          site=SITE, topic="test/tx", closed=False, reopened={}, notify=Mock(),
                          windows={z:dict(opened=[]) for z in NAMES})
        async def save(**changes):
            rt.settings.update(json.loads(json.dumps(changes)))
        rt.demand=NS(pending=False,save=save)
        self.m=follower.Monitor(rt)

    def setup_log(self):
        tmp=TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.rt.directory=Path(tmp.name)
        self.path=self.rt.directory/"packet_log.log"
        self.clock=NS(time=lambda:self.now,monotonic=lambda:self.now)
        self.now=NOW
        for mock in (patch.object(follower,"time",self.clock),
                     patch.object(follower.asyncio,"sleep",AsyncMock())):
            mock.start()
            self.addCleanup(mock.stop)
        self.rt.site=dict(SITE,floor=None,relay=None,
            sensors={"00":"sensor.test_temperature","01":"22:000001"},
            heads={"04:000001":"01","04:000002":"01"})
        self.m=follower.Monitor(self.rt)
        self.m.started=self.m.fast_floor=NOW-100
        self.rt.hass.async_add_executor_job=AsyncMock(side_effect=lambda fn,*args:fn(*args))
        self.m.next_read=NOW+500

    def packet(self,age,msg):
        stamp=datetime.fromtimestamp(self.now-age,timezone.utc).isoformat()
        with self.path.open("a") as out:out.write(stamp+" "+msg+"\n")
        os.utime(self.path,(self.now,self.now))

    async def step(self,seconds=0,ready=True):
        self.now+=seconds
        _,_,seen,_,points=zones.inspect(self.rt.directory,self.now,None,self.rt.site)
        return await self.m.observe(points,seen,self.now,ready)

    def messages(self):
        return [json.loads(c.args[2])["msg"].split() for c in mqtt.async_publish.await_args_list]

    async def test_primary_replay(self):
        self.setup_log()
        sensors=self.rt.site["sensors"]
        expected=[]
        for i,kind in enumerate(("22","22","22","03","04","04","04"),1):
            src=sensors[f"{i:02}"]=f"{kind}:{i:06}"
            seq="200" if kind=="03" else "---"
            frame=f"I {seq} {src} --:------ {src} 30C9 003 0{int(kind=='03')}07"
            self.packet(40,"-50 "+frame+"01")
            original=frame+("08" if kind=="03" else "02")
            self.packet(30,"-50 "+original)
            self.packet(20,"... "+frame+"03")
            self.packet(15,"-50 "+frame[:-2]+"7FFF")
            expected.append(original.split())
        self.packet(2,"-45 I --- 04:000002 --:------ 04:000002 30C9 003 000812")
        ctl=f"I --- {CTL} --:------ {CTL} 30C9 003 000810"
        self.packet(1,"... "+ctl)
        self.assertFalse(await self.step())
        self.packet(0,"-40 "+ctl)
        await self.step()
        await self.step(1)
        self.assertEqual(self.messages(),expected[:1])
        for _ in range(8):await self.step(5)
        self.assertEqual(self.messages(),expected)
        self.m=follower.Monitor(self.rt)
        self.m.active=self.rt.settings["follow_touch"]
        self.m.next_read=NOW+500
        self.packet(0,"-40 "+ctl)
        await self.step(5)
        self.assertEqual(self.messages(),expected)

    async def test_replay_stop(self):
        self.setup_log()
        self.rt.site["sensors"].update({"02":"22:000002","03":"22:000003"})
        for i in range(1,4):
            src=f"22:{i:06}"
            self.packet(3901 if i==1 else 10,f"-44 I --- {src} --:------ {src} 30C9 003 000700")
        self.packet(0,f"-44 I --- {CTL} --:------ {CTL} 1F09 003 FF073F")
        await self.step()
        self.rt.settings["enabled"]=False
        await self.step(5)
        self.rt.settings["enabled"]=True
        await self.step(5)
        self.assertEqual([msg[2] for msg in self.messages()],["22:000002"])

    rq=f"-40 RQ --- 04:000001 {CTL} --:------ 0004 002 0100"
    probe_msg=f"RQ --- 18:900002 {CTL} --:------ 2349 002 0000"

    def prepare_fast(self):
        self.setup_log()
        self.m.active=True
        self.packet(45,f"-44 I --- {CTL} --:------ {CTL} 2349 007 01076C02FFFFFF")
        self.packet(18,self.rq)
        self.packet(12,"-42 I --- 22:000001 --:------ 22:000001 30C9 003 000715")

    async def test_fast_transfer(self):
        self.prepare_fast()
        self.packet(2,self.rq)
        await self.step()
        self.assertFalse(self.messages())
        self.now+=5
        self.packet(0,"... "+self.probe_msg)
        self.assertTrue(await self.step())
        self.assertEqual(self.messages(),[self.probe_msg.split()])
        self.assertTrue(await self.step(4))
        self.assertFalse(await self.step(1))
        self.assertEqual(self.rt.settings["manual"]["01"]["target"],19)
        self.assertFalse(await self.step(5))
        self.m=follower.Monitor(self.rt)
        self.assertFalse(await self.step(5))
        self.packet(0,f"-45 W --- {CTL} 04:000001 --:------ 2309 003 010640")
        self.assertTrue(await self.step())

    async def test_hr92_questions(self):
        for question in ("1F09 001 00","313F 001 00","0100 005 006E6CFFFF","0100 001 00"):
            with self.subTest(question=question):
                self.prepare_fast()
                self.packet(7,self.rq.replace("0004 002 0100",question))
                self.packet(0,"... "+self.probe_msg)
                self.assertTrue(await self.step())
                self.assertIsNotNone(self.m.fast_echo)
                self.assertFalse(await self.step(6))

    async def test_reject_requests(self):
        self.prepare_fast()
        for wrong in ("1F09 001 01","313F 002 00","0100 005 00","2309 001 01"):
            self.packet(7,self.rq.replace("0004 002 0100",wrong))
        for age,frame in [(18,self.rq),(17.9,self.rq),(95,self.rq),
                (10,self.rq.replace("-40","...")),(9,self.rq.replace("0100","0000")),
                (8,self.rq.replace("000001 ","000002 ",1)),(7,self.rq.replace(CTL,"01:900008")),
                (6,self.rq.replace("RQ","I")),(6,self.rq.replace("RQ","W"))]:
            self.packet(age,frame)
        self.assertTrue(await self.step())
        self.assertFalse(self.messages())

    async def test_fast_abort(self):
        for reason in ("controller","mqtt","radio","disabled","timeout","missing","single"):
            with self.subTest(reason=reason):
                mqtt.async_publish.reset_mock()
                self.rt.settings.update(enabled=True,manual={})
                self.prepare_fast()
                self.packet(6,self.rq)
                if reason=="single":self.now+=79
                if reason!="missing":self.packet(0,"... "+self.probe_msg)
                self.assertTrue(await self.step())
                self.assertEqual(self.m.fast_echo is None,reason in ("missing","single"))
                if reason=="controller":
                    self.packet(0,f"-50 RP --- {CTL} 04:000001 --:------ 2309 003 010640")
                if reason=="mqtt":
                    self.m.mqtt(f"-40 RQ --- {CTL} 04:000001 --:------ 0004 002 0100".split())
                if reason=="disabled":self.rt.settings["enabled"]=False
                self.assertTrue(await self.step(16 if reason=="timeout" else 6,reason!="radio"))
                self.rt.settings["enabled"]=True
                self.assertTrue(await self.step(6))
                self.assertIsNone(self.m.fast_echo)
                self.assertLessEqual(len(self.messages()),1)

    async def test_send_guards(self):
        self.prepare_fast()
        rt=self.rt
        rt.touch=self.m
        rt.hass.states=NS(get=lambda key:None)
        rt.hass.config_entries=NS(async_get_entry=lambda key:NS(state=NS(value="loaded")))
        rt.sync_cancel=None
        rt.tick=AsyncMock()
        rt.collision=AsyncMock()
        self.packet(8,self.rq)
        self.packet(0,"... "+self.probe_msg)
        await self.step()
        self.assertFalse(await self.step(6))
        self.assertFalse(await zones.controller_present(rt,self.now))
        def echo(hass,topic,body,**opts):
            self.packet(0,"... "+json.loads(body)["msg"])
        mqtt.async_publish.side_effect=echo
        self.addCleanup(setattr,mqtt.async_publish,"side_effect",None)
        request=NS(retain=False,payload=json.dumps(dict(msg=
            f"-41 RQ --- 04:000001 {CTL} --:------ 1F09 001 00")))
        with patch.object(runtime,"time",self.clock),patch.object(demand,"time",self.clock):
            await runtime.Local.update(rt,True)
            self.assertEqual(rt.status,"actief")
            self.assertEqual([m[5] for m in self.messages()[1:]],["1F09","2309"])
            rt.answers={}
            await runtime.Local.receive(rt,request)
            self.assertEqual(self.messages()[-1][0],"RP")
            radiator=demand.Demand(rt)
            rt.store=NS(async_save=AsyncMock())
            await radiator.send(0)
            self.assertEqual(radiator.last,0)
            count=len(self.messages())
            self.packet(0,f"-44 I --- {CTL} --:------ {CTL} 1F09 003 FF073F")
            self.assertTrue(await zones.controller_present(rt,self.now))
            await radiator.send(0)
            rt.answers.clear()
            await runtime.Local.receive(rt,request)
            await runtime.Local.update(rt,True)
            self.assertTrue(self.m.active)
            self.assertEqual([m[2] for m in self.messages()[count:]],["22:000001"])
        for settings in ({},{"local_since":NOW},{"touch_cutoff":NOW},
                         {"touch_cutoff":NOW+1,"local_since":NOW}):
            self.assertEqual(handover.cutoff(settings,NOW+10),0)

    async def test_keep_confirmed_until_switch(self):
        p={}
        add(p,NOW-421,"0107D002FFFFFF")
        add(p,NOW-421,"00076C03000007")
        add(p,NOW-421,"010700",code="30C9")
        add(p,NOW-420,"0107D0",code="2309")
        self.m.active=True
        for offset in (0,10,20):
            self.assertTrue(await self.m.observe(p,set(),NOW+offset,True,False))
            room=self.rt.rooms["01"]
            self.assertEqual((room["target"],room["touch_mode"]),(20,"Permanent"))
            self.assertIsNone(room["current"])
            self.assertIsNone(self.rt.rooms["00"]["target"])
            self.assertIsNone(self.rt.rooms["00"]["touch_mode"])
        self.m.quiet_since=time.monotonic()-441
        self.m.probes=[time.monotonic()-130,time.monotonic()-21]
        self.assertFalse(await self.m.observe(dict(p,recent_rf=(NOW,True)),{"a","b"},NOW+21,True,False))
        self.assertEqual(self.rt.settings["manual"]["01"]["target"],20)
        self.assertNotIn("00",self.rt.settings["manual"])

    async def takeover(self,points):
        self.m.active=True
        self.m.last=NOW-421
        self.m.quiet_since=time.monotonic()-430
        self.m.probes=[time.monotonic()-120,time.monotonic()-20]
        return await self.m.observe(dict(points,recent_rf=(NOW,True)),{"a","b"},NOW,True)

    async def test_switches_restart_window_resume(self):
        p={}
        add(p,NOW-425,"00076C01FFFFFF")
        add(p,NOW-424,"0107D002FFFFFF")
        await self.m.observe(p,set(),NOW-423,True,False)
        self.assertEqual(self.rt.settings["manual"],{})
        self.m=follower.Monitor(self.rt)
        self.assertFalse(await self.takeover({}))
        manual=json.loads(json.dumps(self.rt.settings["manual"]))
        def plan(hours,rows=None):
            return zones.plan(WEEK,NOW+hours*3600,rows or {},manual,SITE)
        self.assertEqual(plan(5)["00"]["target"],19)
        self.assertEqual(plan(5,{"00":dict(reported_open=True)})["00"]["target"],5)
        self.assertEqual(plan(6)["00"]["target"],16)
        self.assertEqual(plan(6)["01"]["target"],20)
        self.assertEqual(plan(8)["01"]["target"],16)
        manual.pop("00")
        self.assertFalse(plan(1)["00"]["manual"])

    async def test_no_inheritance(self):
        for suffix in ("00FFFFFF","02FFFFFF","01FFFFFF","04FFFFFF","03FFFFFF","05FFFFFF"):
            self.m=follower.Monitor(self.rt)
            p={}
            add(p,NOW-430,"00076C"+suffix)
            add(p,NOW-423,"000640","I","2309")
            add(p,NOW-422,"00076C02FFFFFF","RP")
            self.assertFalse(await self.takeover(p))
            self.assertEqual(self.rt.settings["manual"],{})

    async def test_modes(self):
        for payload,valid in [("076C04FFFFFF000F0F0107EB",True),
                              ("076C04FFFFFF00070F0107EB",False),
                              ("076C0300001E",True),("076C03000001",False),
                              ("076C00FFFFFF",False),("01F402FFFFFF",True),
                              ("7FFF01FFFFFF",False),("076C04FFFFFF",False),
                              ("076C05FFFFFF",False),("076C02FFFFFF",True)]:
            self.m=follower.Monitor(self.rt)
            p={}
            add(p,NOW-425,"00"+payload)
            await self.takeover(p)
            self.assertEqual(bool(self.rt.settings["manual"]),valid,payload)

    async def test_explicit_five_vs_window_and_schedule(self):
        for opened,code,payload,expected in [
            (False,"2349","0001F401FFFFFF",True),
            (True,"2349","0001F401FFFFFF",False),
            (False,"2349","0001F400FFFFFF",False),
            (False,"2309","0001F4",False),
        ]:
            self.m=follower.Monitor(self.rt)
            p={}
            self.rt.windows["00"]["opened"]=["test"] if opened else []
            add(p,NOW-425,payload,code=code)
            await self.takeover(p)
            manual=self.rt.settings["manual"]
            self.assertEqual("00" in manual,expected)
            rows={"00":dict(reported_open=opened)}
            room=zones.plan(WEEK,NOW,rows,manual,SITE)["00"]
            self.assertEqual(room["target"],5 if opened or expected else 16)
            self.assertEqual(room["manual"],expected)

    async def test_window_and_stale(self):
        p={}
        self.rt.windows["00"]["opened"]=["test"]
        add(p,NOW-425,"00076C02FFFFFF")
        add(p,NOW-1200,"01076C02FFFFFF")
        await self.takeover(p)
        self.assertEqual(self.rt.settings["manual"],{})

    async def test_read(self):
        p={}
        add(p,NOW-1,"00076C",code="2309")
        await self.m.observe(p,set(),NOW,True)
        await self.m.observe(p,set(),NOW+1,True)
        mqtt.async_publish.assert_awaited_once()
        self.assertEqual(json.loads(mqtt.async_publish.await_args.args[2])["msg"],
                         "RQ --- 18:900002 01:900001 --:------ 2349 002 0000")
        self.assertFalse(self.rt.rooms["00"]["manual"])

    async def test_forward(self):
        p={}
        add(p,NOW-450,"00064000FFFFFF")
        await self.m.observe(p,set(),NOW-445,True,False)
        registry.async_get.return_value.async_get.return_value=NS(config_entry_id="test",disabled_by=False)
        with patch.object(follower,"time",NS(time=lambda:NOW-440)), patch.object(follower.asyncio,"timeout",contextlib.nullcontext,create=True):
            await self.m.forward("00",19)
        add(p,NOW-438,"00076C",code="2309")
        add(p,NOW-437,"00064002FFFFFF","RP")
        await self.m.observe(p,set(),NOW-436,True,False)
        self.assertIn("00",self.m.pending)
        add(p,NOW-435,"00076C01FFFFFF","RP")
        await self.takeover(p)
        self.assertEqual(self.rt.settings["manual"]["00"]["target"],19)

    async def test_return_during_save(self):
        save=self.rt.demand.save
        async def collision(**changes):
            await save(**changes)
            if not changes["follow_touch"]:self.m.detect(NOW)
        self.rt.demand.save=collision
        p={}
        add(p,NOW-425,"00076C02FFFFFF")
        self.assertTrue(await self.takeover(p))
        self.assertTrue(self.rt.settings["follow_touch"])
        self.assertEqual(self.rt.settings["manual"],{})


if __name__=="__main__":
    unittest.main(argv=[sys.argv[0]])
