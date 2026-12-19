"""Controller owned by HA. Never drives the boiler relay directly."""
from .const import DOMAIN
import asyncio,json,logging,time
from pathlib import Path
from homeassistant.components import mqtt
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_track_time_interval,async_call_later
from homeassistant.exceptions import HomeAssistantError
from datetime import timedelta
from .handover import cutoff
from .local_zones import controller_present,inspect,received,plan,frames,require,number
_LOG=logging.getLogger(__name__)
from .topology import fresh

from .radiator_demand import Demand
from .follower import Monitor,FOLLOW
from .equipment import contacts
class Local:
    def __init__(self,hass,entry):
        self.hass=hass
        self.entry=entry
        self.store=Store(hass,1,"evohome_controller.local_control")
        self.directory=Path(hass.config.path(entry.data["directory"]))
        self.lock=asyncio.Lock()
        self.listeners=set()
        self.rooms={}
        self.windows={}
        self.reopened={}
        self.status="opstarten"
        self.last=0
        self.due=0
        self.sent=None
        self.closed=False
        self.sync_cancel=None
        self.retry=0
        self.observed={}
        self.demand=Demand(self)
        self.touch=Monitor(self)

    async def load(self):
        import copy
        self.site=copy.deepcopy(dict(self.entry.data))
        self.site["sensors"]=dict(self.site["sensors"])
        self.topic=self.site["topic"]+"/tx"
        self.settings=await self.store.async_load()
        if self.settings is None:
            self.settings=dict(week=fresh(self.site,self.hass.config.time_zone),manual={},enabled=False)
            await self.store.async_save(self.settings)
        if self.settings.get("sensor"):
            self.site["sensors"][self.site["replacement"]]=self.settings["sensor"]
        plan(self.settings["week"],time.time(),{}, {},self.site)
        self.answers={}
        self.demand.start()
        self.touch.active=self.settings.get("follow_touch",False)
        self.touch.resume_at=self.settings.get("local_since",0)
        if self.touch.active:self.touch.quiet_since=time.monotonic()
        self.unsubscribe=await mqtt.async_subscribe(self.hass,self.site["topic"]+"/rx",self.receive,qos=0)
        await self.tick(None,False)
        self.cancel=async_track_time_interval(self.hass,self.tick,timedelta(seconds=5))
    def stop(self):
        self.closed=True
        if self.demand.cancel:self.demand.cancel()
        self.unsubscribe()
        self.cancel()
        if self.sync_cancel:self.sync_cancel()
    async def save_week(self,base,doc,targets):
        async with self.lock:
            if self.closed or self.settings["week"]!=base:return False
            plan(doc,time.time(),{},{},self.site)
            cfg=dict(self.settings,week=doc)
            await self.store.async_save(cfg)
            self.settings=cfg
        await self.tick(None)
        return True

    async def change_sensor(self,eid):
        async with self.lock:
            cfg=dict(self.settings,sensor=eid)
            await self.store.async_save(cfg)
            self.settings=cfg
            self.site["sensors"][self.site["replacement"]]=eid
        await self.tick(None)

    async def receive(self,message):
        ID=self.site["controller"]
        HEADS=self.site["heads"]
        if self.closed or message.retain or not self.settings["enabled"]:return
        try:
            a=json.loads(message.payload)["msg"].split()
            if self.touch.mqtt(a) or self.touch.active:return
            if len(a)==9:a=a[1:]
            if len(a)!=8 or a[0]!="RQ" or a[2] not in HEADS or a[3]!=ID:return
            if a[4:]!=["--:------","1F09","001","00"]:return
        except (KeyError,AttributeError,TypeError,ValueError):return
        mono=time.monotonic()
        wait=self.due-mono
        if self.status!="actief" or not 1<wait<=186 or mono-self.answers.get(a[2],-10)<2:return
        self.answers[a[2]]=mono
        if await controller_present(self,time.time()):return
        if self.closed or self.touch.active or not self.settings["enabled"]:return
        remain=self.due-time.monotonic()
        if not 1<remain<=186:return
        reply=f"RP --- {ID} {a[2]} --:------ 1F09 003 00{round(remain*10):04X}"
        await mqtt.async_publish(self.hass,self.topic,json.dumps(dict(msg=reply)),qos=0,retain=False)
    def notify(self):
        for fn in tuple(self.listeners):fn()
    async def change(self,z,value):
        if value is not None and not (number(value,5,22) and value*2==int(value*2)):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="choose_5_22_c_in_steps_of_0_5_c")
        async with self.lock:
            if self.touch.active:
                await self.touch.forward(z,value)
                return
            if self.closed or self.status!="actief":raise HomeAssistantError(translation_domain=DOMAIN, translation_key="local_transmitter_paused")
            if value is not None and (self.rooms[z]["window"] or self.rooms[z]["current"] is None):
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="window_open_or_no_recent_temperature_reading")
            cmd=dict(self.settings["manual"])
            if value is None:cmd.pop(z,None)
            else:cmd[z]=dict(at=time.time(),zone=z,target=value)
            cfg=dict(self.settings,manual=cmd)
            await self.store.async_save(cfg)
            self.settings=cfg
        await self.tick(None)
        if self.status!="actief":raise HomeAssistantError(translation_domain=DOMAIN, translation_key="saved_transmission_is_still_unconfirmed")
    async def collision(self):
        self.touch.detect(time.time())
    async def tick(self,_,publish=True):
        if self.closed or self.lock.locked():return
        async with self.lock:
            before=self.status
            try:
                async with asyncio.timeout(16):await self.update(publish)
            except Exception as exc:
                self.status="gepauzeerd: "+type(exc).__name__
                self.retry=time.monotonic()+60
                if before!=self.status:_LOG.exception("Evohome zoneregeling gepauzeerd")
            if publish and not self.closed and not self.touch.active:
                try:
                    async with asyncio.timeout(6):
                        await self.demand.update(self.status=="actief")
                except Exception:
                    self.demand.status="storing"
                    self.demand.until=0
                    self.demand.last=None
                    _LOG.exception("Radiatorvraag mislukt")
            self.notify()
    async def update(self,publish):
        ID=self.site["controller"]
        job=self.hass.async_add_executor_job
        now=time.time()
        s=self.hass.states.get(self.site["sensors"][self.site["replacement"]])
        aw=None
        if s and s.attributes.get("unit_of_measurement")=="°C":
            try:aw=(s.last_reported.timestamp(),float(s.state))
            except ValueError:pass
        rows,ctl,seen,echoes,points=await job(inspect,self.directory,now,aw,self.site)
        ram=self.hass.config_entries.async_get_entry(self.site["ram_entry"])
        ready=bool(ram and ram.state.value=="loaded")
        previous=self.windows
        self.windows=contacts(self,rows,points,now)
        for z,info in self.windows.items():
            if previous.get(z,{}).get("opened") and not info["opened"]:self.reopened[z]=now
        if await self.touch.observe(points,seen,now,ready,publish):
            for z,room in self.rooms.items():room["window"]=bool(self.windows[z]["opened"])
            if not self.settings["enabled"]:self.status="zender uit"
            return
        manual={z:c for z,c in self.settings["manual"].items() if c.get("at",0)>=self.touch.resume_at}
        self.rooms=plan(self.settings["week"],now,rows,manual,self.site)
        self.observed={k:v for k,v in points.items() if k in ("floor","relay") or (k.startswith("demand/") and v[0]>=max(self.touch.resume_at,self.reopened.get(self.site["heads"].get(k[7:]),0)))}
        if not self.settings["enabled"]:
            self.status="zender uit"
            return
        if ctl and points["touch_seen"][0]>cutoff(self.settings,now):
            await self.collision()
            return
        if not publish or self.closed:return
        ram=self.hass.config_entries.async_get_entry(self.site["ram_entry"])
        if not ram or ram.state.value!="loaded":
            self.status="RAMSES CC niet beschikbaar"
            return
        if len(seen)<min(2,len(rows)):
            self.status="wacht op RF"
            return
        mono=time.monotonic()
        if mono<self.retry:return
        payload=frames(self.rooms,self.site)
        sync=mono>=self.due
        if not sync and self.sent==payload[1]:
            self.status="actief"
            return
        batch=payload if sync else payload[1:]
        start=time.time()
        for m in batch:
            if self.closed or self.touch.active:return
            if await controller_present(self,start):
                await self.collision()
                return
            if self.closed or self.touch.active or not self.settings["enabled"]:return
            await mqtt.async_publish(self.hass,self.topic,json.dumps(dict(msg=m)),qos=0,retain=False)
        expected={tuple(m.split()) for m in batch}
        for i in range(24):
            await asyncio.sleep(.25)
            for t,rssi,a in await job(received,self.directory,start,ID):
                if rssi=="...":expected.discard(a)
            if not expected:break
        if self.touch.active:return
        require(not expected,"RF echo")
        self.sent=payload[1]
        if sync and not self.closed:
            self.due=mono+185.5
            if self.sync_cancel:self.sync_cancel()
            self.sync_cancel=async_call_later(self.hass,max(.1,self.due-time.monotonic()+.03),self.tick)
        self.last=time.time()
        self.status="actief"
