"""Report only this controller radiator demand. The HCE80 owns its own request."""
from .const import DOMAIN
import asyncio
import json
import logging
import time
from homeassistant.components import mqtt
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.exceptions import HomeAssistantError
from .local_zones import controller_present, received, number

LOG=logging.getLogger(__name__)
MAX_AGE=1200
TEST_SECONDS=180

def calculate(site,rooms,points,now):
    result={}
    for head,z in site["heads"].items():
        t,d=points.get("demand/"+head,(0,None))
        room=rooms.get(z)
        if not room or room["window"] or room["current"] is None:continue
        if not (0<=now-t<MAX_AGE and number(d,0,100)):continue
        if room.get("multiple"):
            if head not in room["samples"]:continue
            if t<room.get("changed",0):continue
        elif room["target"]<=room["current"] and d:continue
        if room["manual"] and t<room.get("changed",0):continue
        result[head]=d
    return result

def packet(ctl,value):
    if not number(value,0,100):raise ValueError("range")
    return f" I --- {ctl} --:------ {ctl} 0008 002 FC{round(value*2):02X}"

class Demand:
    def __init__(self,rt):
        self.rt=rt
        self.until=0
        self.last=None
        self.at=0
        self.active={}
        self.status="uit"
        self.pending=False
        self.next_try=0
        self.stopping=False
        self.cancel=None

    def start(self):
        self.cancel=self.rt.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP,self.shutdown)
        self.pending=bool(self.rt.settings.get("radiator_pending"))
    async def shutdown(self,event=None):
        self.stopping=True
        async with self.rt.lock:
            if self.pending:await self.send(0)
    @property
    def testing(self):return self.until>time.monotonic()
    @property
    def enabled(self):return self.rt.settings.get("radiators",False)
    async def save(self,**changes):
        rt=self.rt
        cfg=dict(rt.settings,**changes)
        await rt.store.async_save(cfg)
        rt.settings=cfg

    async def set_mode(self,on,test):
        rt=self.rt
        async with rt.lock:
            if on and (self.stopping or not rt.settings["enabled"] or rt.status!="actief"
                       or not rt.site.get("relay") or not rt.site.get("heads")):
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="check_the_transmitter_bdr91_and_hr92")
            if test:
                if on and self.enabled:raise HomeAssistantError(translation_domain=DOMAIN, translation_key="forwarding_is_already_enabled")
                if on and self.until:raise HomeAssistantError(translation_domain=DOMAIN, translation_key="test_already_running")
                self.until=time.monotonic()+TEST_SECONDS if on else 0
            else:
                if on and self.until:raise HomeAssistantError(translation_domain=DOMAIN, translation_key="stop_the_test_first")
                await self.save(radiators=on)
            if not self.enabled and not self.testing and self.pending:await self.send(0)
        await rt.tick(None)

    async def send(self,value):
        rt=self.rt
        if getattr(getattr(rt,"touch",None),"active",False):return
        ctl=rt.site["controller"]
        job=rt.hass.async_add_executor_job
        start=time.time()
        if await controller_present(rt,start):
            self.status="EvoTouch gedetecteerd"
            return
        msg=packet(ctl,value)
        if value and not self.pending:
            await self.save(radiator_pending=True)
            if await controller_present(rt,start):return
        if value and (self.stopping or not (self.testing or self.enabled)):return
        self.pending=True
        self.last=None
        self.next_try=time.monotonic()+15
        if getattr(getattr(rt,"touch",None),"active",False):return
        await mqtt.async_publish(rt.hass,rt.topic,json.dumps(dict(msg=msg)),qos=0,retain=False)
        for _ in range(12):
            await asyncio.sleep(.25)
            if any(rssi=="..." and tuple(a)==tuple(msg.split())
                   for t,rssi,a in await job(received,rt.directory,start,ctl)):
                self.last=value
                self.at=time.monotonic()
                self.status="radio-echo"
                if not value:
                    await self.save(radiator_pending=False)
                    self.pending=False
                return
        self.status="geen radio-echo"
        self.last=None
        self.until=0
        if self.enabled:await self.save(radiators=False)

    async def update(self,valid):
        rt=self.rt
        now=time.monotonic()
        if self.until and now>=self.until:self.until=0
        self.active=calculate(rt.site,rt.rooms,rt.observed,time.time()) if valid else {}
        ready=valid and not self.stopping and (self.enabled or self.testing) and rt.settings["enabled"]
        v=max(self.active.values(),default=0) if ready else 0
        if not v and not self.pending:
            self.status="geen vraag" if ready else "uit"
            return
        if now<self.next_try and self.last is None:return
        if v and self.last==v and now-self.at<300:return
        if v and self.last and now-self.at<30:return
        await self.send(v)
