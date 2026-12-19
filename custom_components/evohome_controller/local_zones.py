"""Local native heating data model. Only schedule and temperature broadcasts."""
from datetime import datetime
import math,re
from . import planner
from .handover import QUIET, cutoff
def require(ok,reason="local week"):
    if not ok:raise ValueError(reason)
def number(v,lo,hi):
    return type(v) in (float,int) and math.isfinite(v) and lo<=v<=hi
EMPTY="--:------"


def radio(line,site):
    SENSORS,HEADS,ID,FLOOR,RELAY=site["sensors"],site["heads"],site["controller"],site["floor"],site["relay"]
    a=line.split()
    if len(a)!=10 or a[2]!="I" or a[5]!=EMPTY:
        return None
    src,peer,code=a[4],a[6],a[7]
    if src not in (*SENSORS.values(),*HEADS,FLOOR,RELAY):
        return None
    try:
        when=datetime.fromisoformat(a[0])
        b=bytes.fromhex(a[9])
        if when.tzinfo is None or len(b)!=int(a[8]) or not -120<=int(a[1])<0:
            return None
    except ValueError:
        return None
    at=when.timestamp()
    if code=="30C9" and src==peer and len(b)==3 and (src in SENSORS.values() or src in HEADS):
        idx=1 if src.startswith("03:") else 0
        if b[0]!=idx:
            return None
        value=int.from_bytes(b[1:],"big",signed=True)/100
        return src,at,value if -10<=value<=45 else None
    if src in HEADS and peer==ID and b and b[0]==int(HEADS[src],16):
        if code=="3150" and len(b)==2:
            return "demand/"+src,at,b[1]/2 if b[1]<=200 else None
        if code=="12B0" and len(b)==3:
            return "window/"+src,at,b[1]==200 if b[1] in (0,200) else None
    if src==peer==FLOOR and code=="0008" and len(b)==2 and b[0]==252:
        return "floor",at,b[1]/2 if b[1]<=200 else None
    if src==peer==RELAY and code=="3EF0" and len(b)==3 and b[0]==0:
        return "relay",at,b[1]==200 if b[1] in (0,200) else None
    return None


def events(doc,now,site):
    ID=site["controller"]
    ZONES=sorted(site["names"])
    NAMES=[site["names"][z] for z in ZONES]
    from zoneinfo import ZoneInfo
    TZ=ZoneInfo(doc["timezone"])
    require(doc["controller"]==ID and doc["timezone"]==TZ.key and set(doc["plans"])==set(ZONES))
    dt=datetime.fromtimestamp(now,TZ)
    result={}
    for z,name in zip(ZONES,NAMES):
        plan=doc["plans"][z]
        require(plan["name"]==name)
        pts=planner.validate(plan["points"])
        require({p["day"] for p in pts}==set(range(7)))
        result[z]=planner.evaluate(pts,dt)
        require(result[z] is not None)
    return result

def plan(doc,now,rows,changes,site):
    SENSORS,ZONES=site["sensors"],sorted(site["names"])
    switches=events(doc,now,site)
    result={}
    for z in ZONES:
        ev=switches[z]
        src=rows.get(z,{})
        age=src.get("age_s")
        v=src.get("measured")
        valid=src.get("source")==SENSORS[z] and number(age,0,1200 if z==site["replacement"] else 3900) and number(v,-5,40)
        c=changes.get(z,{})
        stamp=c.get("at")
        manual=c.get("target")
        inherited=c.get("origin")=="evotouch"
        deadline=c.get("until") if inherited else (stamp+14400 if type(stamp) in (float,int) else None)
        ok=(number(stamp,ev["start"],now) and number(manual,5,22) and manual*2==int(manual*2)
             and number(deadline,now,float("inf")) and now<deadline and c.get("zone")==z)
        target=manual if ok else ev["target"]
        opened=src.get("reported_open") is True
        if opened:target=5
        multiple=z!=site["replacement"] and sum(k==z for k in site["heads"].values())>1
        result[z]=dict(name=site["names"][z],target=target,current=v if valid else None,
            measured_at=now-age if valid else None,source="HR92-gemiddelde" if multiple else SENSORS[z],samples=src.get("samples",{}),multiple=multiple,manual=ok,window=opened,
            changed=stamp if ok else ev["start"],scheduled=ev["target"],until=min(ev["next"],deadline) if ok else ev["next"])
    return result

def frames(rooms,site):
    ID,ZONES=site["controller"],sorted(site["names"])
    require(set(rooms)==set(ZONES),"inventory")
    goals=temps=""
    for z in ZONES:
        v=rooms[z]["current"]
        t=rooms[z]["target"]
        require(number(t,5,22) and t*2==int(t*2),"invalid target")
        goals+=z+format(round(t*100),"04X")
        if v is not None:
            require(number(v,-5,40),"invalid sample")
            temps+=z+format(round(v*100)&65535,"04X")
    return [f" I --- {ID} {EMPTY} {ID} {code} {len(data)//2:03d} {data}"
           for code,data in (("1F09","FF073F"),("2309",goals),("30C9",temps)) if data]


from .follower import record

def inspect(directory,now,aw,site):
    SENSORS,HEADS,ID,FLOOR,RELAY=site["sensors"],site["heads"],site["controller"],site["floor"],site["relay"]
    AWTRIX=SENSORS[site["replacement"]]
    points={}
    seen=set()
    controller=False
    echoes={}
    for path in directory.glob("packet_log.log*"):
        if path.suffix==".gz" or path.stat().st_mtime<now-4800:continue
        with path.open(errors="replace") as f:
            for line in f:
                if not line.endswith("\n"):continue
                a=line.split()
                if len(a)!=10:continue
                try:
                    ts=datetime.fromisoformat(a[0])
                    if ts.tzinfo is None:continue
                    t=ts.timestamp()
                    if not -2<=now-t<4800:continue
                except ValueError:continue
                if a[1]=="...":
                    if a[4]==ID and now-t<20:echoes[tuple(a[2:])]=t
                    continue
                if not re.fullmatch(r"-[0-9]{1,3}",a[1]) or not -120<=int(a[1])<0:continue
                if a[4]==ID:
                    record(points,a,t)
                    if now-t<QUIET:controller=True
                if a[4] in (*SENSORS.values(),*HEADS,FLOOR,RELAY) and now-t<QUIET:
                    seen.add(a[4])
                    if now-t<180:points["recent_rf"]=(t,True)
                p=radio(line,site)
                src=a[4]
                request=(src in HEADS and src.startswith("04:") and a[2]=="RQ"
                         and re.fullmatch(r"---|[0-9]{3}",a[3]) and a[5:7]==[ID,EMPTY]
                         and tuple(a[7:]) in {
                             ("0004","002",HEADS[src]+"00"),
                             ("1F09","001","00"), ("313F","001","00"),
                             ("0100","001","00"), ("0100","005","006E6CFFFF"),
                         })
                if 0<=now-t<=90 and (request or (p and p[2] is not None)):
                    points.setdefault("rf_devices",set()).add(src)
                    if request:
                        points.setdefault("head_requests",{}).setdefault(src,set()).add(t)
                if (p and p[0]==src and a[7:9]==["30C9","003"]
                        and number(p[2],-5,40) and 0<=now-t<=3900
                        and re.fullmatch(r"(03|04|22):[0-9]{6}",src)
                        and re.fullmatch(r"---|[0-9]{3}",a[3])):
                    samples=points.setdefault("originals",{})
                    if t>samples.get(src,(0,))[0]:
                        samples[src]=(t," I "+" ".join(a[3:]))
                if p and p[1]>points.get(p[0],(0,None))[0]:points[p[0]]=p[1:]
    if aw:points[AWTRIX]=aw
    rows={}
    for z,src in SENSORS.items():
        t,v=points.get(src,(0,None))
        members=sorted(h for h,k in HEADS.items() if k==z)
        samples={}
        if len(members)>1 and z!=site["replacement"]:
            for h in members:
                ts,temp=points.get(h,(0,None))
                if 0<=now-ts<=3900 and number(temp,-5,40):
                    samples[h]=(ts,temp)
            t=max((p[0] for p in samples.values()),default=0)
            v=round(math.fsum(p[1] for p in samples.values())/len(samples),2) if samples else None
        windows=[points.get("window/"+h,(0,None)) for h,k in HEADS.items() if k==z]
        rows[z]=dict(source=src,samples=samples,measured=v,age_s=now-t,reported_open=any(
            0<=now-at<3600 and val is True for at,val in windows))
    return rows,controller,seen,echoes,points

def received(directory,start,ID):
    path=directory/"packet_log.log"
    records=[]
    with path.open("rb") as f:
        f.seek(max(0,path.stat().st_size-32768))
        for line in f.read().decode(errors="replace").splitlines():
            a=line.split()
            if len(a)!=10 or a[4]!=ID:continue
            try:t=datetime.fromisoformat(a[0]).timestamp()
            except ValueError:continue
            if t>=start:records.append((t,a[1],tuple(a[2:])))
    return records

async def controller_present(rt, now):
    records=await rt.hass.async_add_executor_job(
        received,rt.directory,now-QUIET,rt.site["controller"])
    boundary=cutoff(rt.settings,now)
    return any(t>boundary and rssi.startswith("-") for t,rssi,_ in records)
