"""Separate physical-controller traffic from gateway echoes."""
from .const import DOMAIN
import asyncio,json,re
from homeassistant.components import mqtt
import time
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .handover import QUIET, confirmed, cutoff, reconcile, transfer
FOLLOW="EvoTouch regelt"

def record(points,a,t):
    def put(key,value):
        if t>=points.get(key,(0,None))[0]:points[key]=(t,value)
    put("touch_seen",True)
    if a[2] not in ("I","RP"):return
    try:
        b=bytes.fromhex(a[9])
        if len(b)!=int(a[8]):return
    except ValueError:return
    code=a[7]
    if code in ("2309","2349"):
        broadcast=a[2]=="I" and a[5]=="--:------" and a[6]==a[4]
        directed=a[6]=="--:------" and re.fullmatch(r"\d{2}:\d{6}",a[5])
        if not (broadcast or directed):return
    if code in ("2309","30C9") and len(b)%3==0:
        for i in range(0,len(b),3):
            z=f"{b[i]:02X}"
            v=int.from_bytes(b[i+1:i+3],"big",signed=True)/100
            if code=="2309":
                v=v if 0<=v<=40 else None
                put("set/"+z,v)
                points.setdefault("history/"+z,[]).append((t,a[2],v,b""))
            else:put("temp/"+z,v if -20<=v<=55 else None)
    if code=="2349" and len(b) in (7,13):
        z=f"{b[0]:02X}"
        v=int.from_bytes(b[1:3],"big")/100
        points.setdefault("history/"+z,[]).append((t,a[2],v,b))
        put("set/"+z,v if 0<=v<=40 else None)
    if code=="2E04" and b:put("system",b[0])

def zone_view(points,z,name,now):
    def read(key,ttl=QUIET):
        t,v=points.get(key,(0,None))
        return (t,v) if -2<=now-t<ttl else (None,None)
    ts,value=read("set/"+z)
    measured,current=read("temp/"+z)
    return dict(name=name,current=current,measured_at=measured,source="EvoTouch",
        target=value,reported_at=ts,manual=False,touch_mode=None,
        scheduled=None,window=None,until=None,changed=0)

class Monitor:
    def __init__(self,rt):
        self.rt=rt
        self.active=False
        self.last=0
        self.quiet_since=None
        self.system=None
        self.pending={}
        self.resume_at=0
        self.probes=[]
        self.next_probe=0
        self.next_read=0
        self.requested={}
        self.generation=0
        self.started=time.time()
        self.fast_floor=self.started
        self.fast_echo=None
        self.replay=[]
        self.next_sample=0
        self.preview={}
        self.preview_until=0

    def reset_fast(self,at):
        self.fast_floor=max(self.fast_floor,at)
        self.fast_echo=None

    async def repeat_sample(self,points,now):
        rt=self.rt
        if not self.replay or time.monotonic()<self.next_sample:return False
        while self.replay:
            src=self.replay.pop(0)
            at,msg=points.get("originals",{}).get(src,(0,None))
            if not msg or not 0<=now-at<=3900:continue
            if rt.closed or not self.active or not rt.settings["enabled"]:break
            self.next_sample=time.monotonic()+2
            await mqtt.async_publish(rt.hass,rt.topic,json.dumps(dict(msg=msg)),qos=0,retain=False)
            return True
        return False

    async def fast_check(self,points,now):
        mono=time.monotonic()
        if self.fast_echo is not None:
            elapsed=mono-self.fast_echo
            if elapsed>15:self.reset_fast(now)
            return 5<=elapsed<=15
        for times in points.get("head_requests",{}).values():
            attempts=sorted(t for t in times if t>max(self.last,self.fast_floor))
            if len(attempts)<2 or attempts[-1]-attempts[0]<5:continue
            if now-attempts[-1]<5:continue
            self.reset_fast(now)
            if await self.probe():
                self.fast_echo=time.monotonic()
            break
        return False

    def display_room(self,z):
        room=self.rt.rooms.get(z,{})
        if not self.active or not room or z not in self.preview or time.monotonic()>=self.preview_until:
            return room
        previous=self.preview[z]
        shown=dict(room)
        waiting=[]
        for key,label in (("current","meting"),("target","doel")):
            if room.get(key) is None and previous.get(key) is not None:
                shown[key]=previous[key]
                waiting.append(label)
                if key=="current":
                    shown.update(measured_at=previous.get("measured_at"),source=previous.get("source"))
        shown["preview"]=waiting
        return shown
    def detect(self,t):
        if not self.active:
            self.preview={z:dict(row) for z,row in getattr(self.rt,"rooms",{}).items()}
            self.preview_until=time.monotonic()+180
        if (not self.active and t>=self.started and self.rt.settings["enabled"]
                and not self.rt.settings.get("follow_touch")):
            site=self.rt.site
            self.replay=list(dict.fromkeys(src for z,src in site["sensors"].items()
                if z!=site["replacement"] and src and src!=site["controller"]))
        self.generation+=1
        self.active=True
        if t>self.last:
            self.reset_fast(t)
            self.probes.clear()
            self.last=t
            self.quiet_since=time.monotonic()-max(0,time.time()-t)
        self.rt.status=FOLLOW if self.rt.settings.get("enabled") else "zender uit"
        self.rt.demand.until=0
        self.rt.demand.active={}
        self.rt.sent=None

    def mqtt(self,a):
        if len(a)==9 and a[1] in ("I","RP","RQ","W") and a[3]==self.rt.site["controller"] and re.fullmatch(r"-[0-9]{1,3}",a[0]) and -120<=int(a[0])<0:
            self.detect(time.time())
            return True
        return False

    async def verify(self,now,ready,seen,points):
        rt=self.rt
        mono=time.monotonic()
        quiet=mono-self.quiet_since
        if not ready or not rt.settings["enabled"] or not seen or not points.get("recent_rf"):return False
        if len(self.probes)>=2:return mono-self.probes[-1]>=15
        if quiet<(255 if not self.probes else 345) or mono<self.next_probe:return False
        self.next_probe=mono+30
        if await self.probe():self.probes.append(mono)
        return False

    async def probe(self):
        rt=self.rt
        generation=self.generation
        gateway=rt.site["topic"].split("/")[-1]
        z=sorted(rt.site["names"])[0]
        if not re.fullmatch(r"18:\d{6}",gateway):return False
        ctl=rt.site["controller"]
        msg=f"RQ --- {gateway} {ctl} --:------ 2349 002 {z}00"
        sent=time.time()
        await mqtt.async_publish(rt.hass,rt.topic,json.dumps(dict(msg=msg)),qos=0,retain=False)
        from .local_zones import received
        for _ in range(10):
            await asyncio.sleep(.2)
            records=await rt.hass.async_add_executor_job(received,rt.directory,sent,gateway)
            if rt.closed or not rt.settings["enabled"] or generation!=self.generation:return False
            if any(sent<=t<=time.time() and rssi=="..." and a==tuple(msg.split()) for t,rssi,a in records):
                return True
        return False

    async def read_mode(self,states,now):
        rt=self.rt
        gateway=rt.site["topic"].split("/")[-1]
        if (rt.closed or not rt.settings["enabled"] or now<self.next_read
                or not 0<=now-self.last<120 or not re.fullmatch(r"18:\d{6}",gateway)):
            return
        for z in sorted(states,key=lambda k:self.requested.get(k,0)):
            state=states[z]
            last=self.requested.get(z,0)
            if now-last<30:continue
            if "mode" in state and now-state["at"]<300 and z not in self.pending:continue
            if rt.windows[z]["opened"]:continue
            self.next_read=now+5
            self.requested[z]=now
            msg=f'RQ --- {gateway} {rt.site["controller"]} --:------ 2349 002 {z}00'
            await mqtt.async_publish(rt.hass,rt.topic,json.dumps(dict(msg=msg)),qos=0,retain=False)
            break

    async def observe(self,points,seen,now,ready,publish=True):
        rt=self.rt
        t=points.get("touch_seen",(0,None))[0]
        if t>cutoff(rt.settings,now) and now-t<QUIET:self.detect(t)
        if not self.active:return False
        if self.quiet_since is None:self.quiet_since=time.monotonic()
        if self.rt.demand.pending:
            self.rt.demand.pending=False
            self.rt.demand.last=None
        previous=rt.settings.get("touch_zones",{})
        states={}
        for z in rt.site["names"]:
            floor=max(self.resume_at,rt.reopened.get(z,0))
            old=previous.get(z,{})
            if old.get("at",0)<=floor:old={}
            state=reconcile(old,points.get("history/"+z,()),now,rt.hass.config.time_zone,floor)
            if rt.windows[z]["opened"]:
                state=dict(at=state.get("at",floor),blocked=True)
            states[z]=state
        if (not rt.settings.get("follow_touch") or rt.settings.get("radiator_pending")
                or previous!=states or rt.settings["manual"]):
            await rt.demand.save(follow_touch=True,radiator_pending=False,manual={},touch_zones=states)
        if not rt.settings["enabled"] or rt.closed or now-self.last>=QUIET:
            self.replay.clear()
        if ready and publish and self.fast_echo is None:
            waiting=any(sum(t>max(self.last,self.fast_floor) for t in times)>=2
                        for times in points.get("head_requests",{}).values())
            if not await self.repeat_sample(points,now) and not waiting:
                await self.read_mode(states,now)
        if not ready or not seen:
            self.probes.clear()
            self.quiet_since=time.monotonic()
        if now-self.last>=QUIET and not points.get("recent_rf"):
            self.quiet_since=time.monotonic()
        generation=self.generation
        healthy=(ready and not rt.closed and rt.settings["enabled"] and points.get("recent_rf")
                 and len(points.get("rf_devices",()))>=2 and len(seen)>=2)
        if not healthy:self.reset_fast(now)
        fast=healthy and publish and await self.fast_check(points,now)
        checked=((publish or len(self.probes)>=2) and not fast and self.fast_echo is None
                 and await self.verify(now,ready,seen,points))
        if fast or (checked and ready and points.get("recent_rf") and len(seen)>=min(2,len(rt.site["names"])) and now-self.last>=QUIET
                and time.monotonic()-self.quiet_since>=QUIET):
            if rt.closed or self.generation!=generation or not rt.settings["enabled"]:return True
            from .local_zones import events
            manual=transfer(states,now,rt.windows)
            if manual:
                switches=events(rt.settings["week"],now,rt.site)
                for z,command in manual.items():
                    command["until"]=switches[z]["next"]
            # Ignore only controller records already examined before this decision.
            boundary=max(cutoff(rt.settings,now),t)
            await rt.demand.save(follow_touch=False,touch_cutoff=boundary,local_since=now,manual=manual,touch_zones={})
            if self.generation!=generation or rt.closed:
                await rt.demand.save(follow_touch=True,local_since=self.resume_at,manual={},touch_zones=states)
                return True
            self.reset_fast(now)
            self.replay.clear()
            self.active=False
            self.pending.clear()
            self.resume_at=now
            rt.due=rt.retry=0
            rt.last=0
            rt.status="opstarten"
            return False
        rt.status=FOLLOW if ready else "EvoTouch · wacht op RAMSES"
        code=points.get("system",(0,None))[1]
        self.system={0:"Automatisch",1:"Verwarming uit",2:"Eco/Boost",3:"Afwezig",4:"Vakantie",6:"Vrije dag",7:"Aangepast"}.get(code,code)
        rt.rooms={z:zone_view(points,z,n,now) for z,n in rt.site["names"].items()}
        if time.monotonic()>=self.preview_until:self.preview.clear()
        for z,old in self.preview.items():
            for key,tag in (("current","temp/"),("target","set/")):
                if points.get(tag+z,(0,None))[0]>self.resume_at:
                    old.pop(key,None)
        for z,state in states.items():
            r=rt.rooms[z]
            mode=state.get("mode")
            until=state.get("until")
            # A confirmed 2349 can outlive the 420 s RF freshness window.
            # Do not extend temperatures or override a newer conflicting setpoint.
            valid=confirmed(state,now)
            stamp,value=points.get("set/"+z,(0,None))
            if valid and (stamp<=state["at"] or value==state["value"]):
                r.update(target=state["value"],reported_at=max(stamp,state["at"]))
            if not valid or state.get("value")!=r["target"]:mode=None
            r.update(manual=mode in (1,2,3,4),until=until if mode else None,
                     touch_mode={0:"Schema",1:"Tot volgende wisseling",2:"Permanent",
                                 3:"Tijdelijk",4:"Tijdelijk"}.get(mode))
            if z in self.pending:
                start,value=self.pending[z]
                if state.get("at",0)>=start and ((value is None and mode==0) or
                        (r["manual"] and value==state["value"])):
                    self.pending.pop(z)
        return True

    async def forward(self,z,value):
        rt=self.rt
        if rt.closed or not rt.settings["enabled"] or rt.status!=FOLLOW or time.time()-self.last>=QUIET:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_recent_connection_to_evotouch")
        reg=er.async_get(rt.hass)
        eid=reg.async_get_entity_id("climate","ramses_cc",rt.site["controller"]+"_"+z)
        item=reg.async_get(eid) if eid else None
        if not item or item.config_entry_id!=rt.site["ram_entry"] or item.disabled_by:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ramses_zone_missing_or_disabled")
        action="reset_zone_mode" if value is None else "set_zone_mode"
        data={"entity_id":eid}
        if value is not None:data.update(mode="advanced_override",setpoint=value)
        start=time.time()
        states=dict(rt.settings.get("touch_zones",{}))
        states[z]=dict(at=start,expected=value)
        self.requested.pop(z,None)
        await rt.demand.save(touch_zones=states)
        self.pending[z]=(start,value)
        try:
            async with asyncio.timeout(12):
                await rt.hass.services.async_call("ramses_cc",action,data,blocking=True)
        except Exception as exc:
            self.pending.pop(z,None)
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ramses_could_not_forward_the_change") from exc
        rt.notify()
