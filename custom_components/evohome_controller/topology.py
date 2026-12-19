"""Discover the selected RAMSES CC controller, never a neighbour."""
import re
from copy import deepcopy
from . import planner

def discover(schema,cfg,entry_id,ctl):
    obj=schema[ctl]
    zones=obj.get("zones",{})
    if not zones or obj.get("_owner")=="other":raise ValueError("zones")
    gw=cfg.get("mqtt_hgi_id","")
    prefix=cfg.get("mqtt_topic","").rstrip("/")
    log=cfg.get("packet_log",{})
    if not (cfg.get("mqtt_use_ha") and re.fullmatch(r"18:\d{6}",gw) and prefix and not set("+#")&set(prefix)
            and log.get("packet_log_path") and log.get("packet_log_prefix","packet_log")=="packet_log"):
        raise ValueError("gateway")
    floor=[k for k,v in schema.items() if isinstance(v,dict) and k.startswith("02:") and v.get("_owner")=="me"]
    names,sensors,heads={},{},{}
    for key,room in sorted(zones.items()):
        z=str(key).upper()
        if not re.fullmatch("0[0-9AB]",z):raise ValueError("index")
        names[z]=room.get("_name") or room.get("name") or "Zone "+z
        sensor=room.get("sensor")
        sensors[z]=sensor if sensor and sensor!=ctl else None
        for device in room.get("actuators") or []:
            if device.startswith("04:"):
                if device in heads:raise ValueError("duplicate")
                heads[device]=z
    return dict(controller=ctl,ram_entry=entry_id,topic=prefix+"/"+gw,
        directory=log["packet_log_path"],names=names,sensors=sensors,heads=heads,
        floor=floor[0] if len(floor)==1 else None,
        relay=(obj.get("system") or {}).get("appliance_control"))

def choices(hass):
    result={}
    for entry in hass.config_entries.async_entries("ramses_cc"):
        if entry.state.value!="loaded":continue
        cfg={**entry.data,**entry.options}
        schema=cfg.get("schema",{})
        live=getattr(getattr(getattr(entry,"runtime_data",None),"client",None),"schema",{}) or {}
        if not isinstance(live,dict):live={}
        merged=deepcopy(dict(schema))
        for key,obj in live.items():
            if not isinstance(obj,dict) or not isinstance(key,str):continue
            base=merged.get(key,{})
            if not isinstance(base,dict):continue
            route={**obj,**base}
            if obj.get("zones") or base.get("zones"):
                route["zones"]=dict(obj.get("zones") or {})
                for z,room in (base.get("zones") or {}).items():
                    route["zones"][z]={**route["zones"].get(z,{}),**room}
            merged[key]=route
        for ctl,obj in merged.items():
            if not (isinstance(ctl,str) and re.fullmatch(r"01:\d{6}",ctl) and isinstance(obj,dict) and obj.get("zones")):continue
            if obj.get("_owner")=="other":continue
            result[entry.entry_id+"_"+ctl]=discover(merged,cfg,entry.entry_id,ctl)
    return result

def fresh(site,tz):
    return dict(controller=site["controller"],timezone=tz,plans={
        z:dict(name=name,points=[dict(day=i,time="00:00",target=5.0) for i in range(7)])
        for z,name in site["names"].items()})

def edit(doc,zone,day,points,days=()):
    if type(day)!=int or not 0<=day<7 or not 1<=len(points)<=8:raise ValueError("day")
    new=deepcopy(doc)
    dest={day,*days}
    if not dest<=set(range(7)):raise ValueError("days")
    room=new["plans"][zone]
    src=[p for p in room["points"] if p["day"] not in dest]
    if any(type(p["target"]) not in (int,float) or not 5<=p["target"]<=22 for p in points):
        raise ValueError("range")
    src.extend(dict(day=d,time=p["time"],target=p["target"]) for d in dest for p in points)
    room["points"]=planner.validate(src)
    return new

def copy_week(doc,source,dest):
    if not dest or source in dest:raise ValueError("dest")
    new=deepcopy(doc)
    for z in dest:
        new["plans"][z]["points"]=deepcopy(doc["plans"][source]["points"])
    return new
