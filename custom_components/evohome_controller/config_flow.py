"""HA installation and schedule editor."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector as sel
from .const import DOMAIN
from .language import text
from .topology import choices,edit,copy_week

def select(pairs,multi=False):
    return sel.SelectSelector(sel.SelectSelectorConfig(
        options=[{"label":name,"value":k} for k,name in pairs],multiple=multi,
        mode=sel.SelectSelectorMode.DROPDOWN))
def required(k,value=None):
    if value is None:return vol.Required(k)
    return vol.Required(k,default=value)
def temp_field():
    return sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor",device_class="temperature"))
def valid_temp(hass,eid):
    s=hass.states.get(eid)
    return s is not None and s.attributes.get("unit_of_measurement")=="°C" and s.attributes.get("device_class")=="temperature"
def labels(names):
    return list(names.items())
def weekdays(hass):
    return text(hass,
        ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        ["Maandag", "Dinsdag", "Woensdag", "Donderdag", "Vrijdag", "Zaterdag", "Zondag"])


def day_selector(multiple=False):
    return sel.SelectSelector(sel.SelectSelectorConfig(
        options=[str(i) for i in range(7)], translation_key="weekday",
        multiple=multiple, mode=sel.SelectSelectorMode.DROPDOWN))


class EvohomeFlow(config_entries.ConfigFlow,domain=DOMAIN):
    VERSION=1
    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Options()

    async def async_step_user(self,user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if not self.hass.config_entries.async_entries("ramses_cc"):
            return self.async_abort(reason="need_ramses")
        try:self.sites=choices(self.hass)
        except (ValueError,TypeError,KeyError):return self.async_abort(reason="gateway")
        if not self.sites:return self.async_abort(reason="no_zones")
        if len(self.sites)==1:
            self.site=next(iter(self.sites.values()))
            return await self.async_step_sensor()
        if user_input:
            self.site=self.sites[user_input["controller"]]
            return await self.async_step_sensor()
        return self.async_show_form(step_id="user",data_schema=vol.Schema({
            required("controller"):select([(k,d["controller"]+" · "+", ".join(d["names"].values())) for k,d in self.sites.items()])}))

    async def async_step_sensor(self,user_input=None):
        site=self.site
        lost=[z for z,s in site["sensors"].items() if not s]
        errs={}
        if user_input:
            z=user_input["zone"]
            if not valid_temp(self.hass,user_input["sensor"]):errs["sensor"]="temperature"
            elif any(x!=z for x in lost):errs["base"]="unresolved"
            else:
                site["replacement"]=z
                site["sensors"][z]=user_input["sensor"]
                return self.async_create_entry(title="Evohome Controller",data=site)
        return self.async_show_form(step_id="sensor",errors=errs,
            description_placeholders={"zones":", ".join(site["names"].values()),"controller":site["controller"]},
            data_schema=vol.Schema({required("zone",lost[0] if len(lost)==1 else None):select(labels(site["names"])),
                                    required("sensor"):temp_field()}))

class Options(config_entries.OptionsFlow):
    @property
    def rt(self):return self.hass.data[DOMAIN+"_local"]
    async def async_step_init(self,user_input=None):
        if DOMAIN+"_local" not in self.hass.data:return self.async_abort(reason="unavailable")
        self.base=self.rt.settings["week"]
        self.names=self.rt.site["names"]
        opts=["day","copy_day","week","sensor","windows","equipment"]
        if len(self.names)<2:opts.remove("week")
        return self.async_show_menu(step_id="init",menu_options=opts)
    async def save(self,doc,targets):
        if not await self.rt.save_week(self.base,doc,targets):return self.async_abort(reason="conflict")
        return self.async_create_entry(title="",data=dict(self.config_entry.options))
    async def async_step_day(self,user_input=None):
        if user_input:
            self.zone=user_input["zone"]
            self.day=int(user_input["day"])
            return await self.async_step_edit()
        return self.async_show_form(step_id="day",data_schema=vol.Schema({
            required("zone"):select(labels(self.names)),required("day"):day_selector()}))
    async def async_step_edit(self,user_input=None):
        old=[p for p in self.base["plans"][self.zone]["points"] if p["day"]==self.day]
        errs={}
        if user_input:
            try:
                points=[]
                for i in range(8):
                    t=user_input.get("time"+str(i))
                    v=user_input.get("temp"+str(i))
                    if not t and v is None:continue
                    if not t or v is None or t[5:] not in ("",":00"):raise ValueError()
                    points.append(dict(time=t[:5],target=v))
                doc=edit(self.base,self.zone,self.day,points)
            except (ValueError,TypeError):errs["base"]="invalid"
            else:return await self.save(doc,[self.zone])
        fields={}
        for i in range(8):
            row=old[i] if i<len(old) else {}
            for k,what,widget in (("time","time",sel.TimeSelector()),("temp","target",sel.NumberSelector(sel.NumberSelectorConfig(min=5,max=22,step=0.5,mode=sel.NumberSelectorMode.BOX,unit_of_measurement="°C")))):
                key=k+str(i)
                marker=vol.Optional(key,description={"suggested_value":row[what]}) if row else vol.Optional(key)
                fields[marker]=widget
        return self.async_show_form(step_id="edit",data_schema=vol.Schema(fields),errors=errs,
            description_placeholders={"zone":self.names[self.zone],"day":weekdays(self.hass)[self.day]})

    async def async_step_copy_day(self,user_input=None):
        errs={}
        if user_input:
            z=user_input["zone"]
            d=int(user_input["day"])
            dest=[int(x) for x in user_input["days"]]
            if not dest or d in dest:errs["base"]="same"
            else:
                pts=[x for x in self.base["plans"][z]["points"] if x["day"]==d]
                try:doc=edit(self.base,z,d,pts,dest)
                except ValueError:errs["base"]="invalid"
                else:return await self.save(doc,[z])
        return self.async_show_form(step_id="copy_day",errors=errs,data_schema=vol.Schema({
            required("zone"):select(labels(self.names)),required("day"):day_selector(),
            required("days"):day_selector(True)}))
    async def async_step_week(self,user_input=None):
        errs={}
        if user_input:
            dest=user_input["targets"]
            try:doc=copy_week(self.base,user_input["source"],dest)
            except ValueError:errs["base"]="same"
            else:return await self.save(doc,dest)
        return self.async_show_form(step_id="week",errors=errs,data_schema=vol.Schema({
            required("source"):select(labels(self.names)),required("targets"):select(labels(self.names),True)}))
    async def async_step_sensor(self,user_input=None):
        rt=self.rt
        errs={}
        if user_input:
            if valid_temp(self.hass,user_input["sensor"]):
                await rt.change_sensor(user_input["sensor"])
                return self.async_create_entry(title="",data=dict(self.config_entry.options))
            errs["sensor"]="temperature"
        return self.async_show_form(step_id="sensor",description_placeholders={"zone":self.names[rt.site["replacement"]]},
            errors=errs,data_schema=vol.Schema({required("sensor",rt.site["sensors"][rt.site["replacement"]]):temp_field()}))


    async def async_step_windows(self,user_input=None):
        if user_input:
            self.contactzone=user_input["zone"]
            return await self.async_step_contact()
        return self.async_show_form(step_id="windows",data_schema=vol.Schema({required("zone"):select(labels(self.names))}))

    async def async_step_contact(self,user_input=None):
        from .equipment import candidates
        from homeassistant.helpers import entity_registry as er
        z=self.contactzone
        rt=self.rt
        current=rt.settings.get("equipment",{}).get("windows",{}).get(z,[])
        if user_input is not None:
            selected=user_input.get("contacts") or []
            reg=er.async_get(self.hass)
            if any((e:=reg.async_get(k)) and e.platform in (DOMAIN,"ramses_cc") for k in selected):
                return self.async_abort(reason="own_contact")
            async with rt.lock:
                cfg=rt.settings.get("equipment",{})
                if rt.closed or self.original!=cfg:return self.async_abort(reason="conflict")
                await rt.demand.save(equipment=dict(cfg,windows={**cfg.get("windows",{}),z:selected}))
            await rt.tick(None)
            return self.async_create_entry(title="",data=dict(self.config_entry.options))
        self.original=rt.settings.get("equipment",{})
        hints=candidates(rt)[1][z]
        field=sel.EntitySelector(sel.EntitySelectorConfig(domain=["binary_sensor","input_boolean"],multiple=True))
        return self.async_show_form(step_id="contact",description_placeholders={"zone":self.names[z],"suggestions":", ".join(hints) or "—"},
            data_schema=vol.Schema({vol.Optional("contacts",default=current):field}))

    async def async_step_equipment(self,user_input=None):
        from .equipment import candidates,SLOTS
        rt=self.rt
        if user_input is not None:
            async with rt.lock:
                cfg=rt.settings.get("equipment",{})
                if rt.closed or self.original!=cfg:return self.async_abort(reason="conflict")
                await rt.demand.save(equipment=dict(cfg,meters={k:user_input.get(k) or "" for k in SLOTS}))
            await rt.tick(None)
            return self.async_create_entry(title="",data=dict(self.config_entry.options))
        self.original=rt.settings.get("equipment",{})
        found=candidates(rt)[0]
        fields={}
        for k in SLOTS:
            current=self.original.get("meters",{}).get(k,found.get(k))
            fields[vol.Optional(k,description={"suggested_value":current} if current else {})]=sel.EntitySelector(sel.EntitySelectorConfig(domain=["sensor","binary_sensor"]))
        return self.async_show_form(step_id="equipment",data_schema=vol.Schema(fields))
