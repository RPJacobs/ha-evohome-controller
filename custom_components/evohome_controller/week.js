(() => {
const language=h=>/^nl(?:[-_]|$)/i.test(h && (h.language || (h.locale && h.locale.language) || (h.config && h.config.language)))?"nl":"en";
const english=(en,nl)=>en;
const dutch=(en,nl)=>nl;
const errors={
  "Kies 5 tot 25 °C in stappen van 0,5.": "Choose 5 to 25 °C in steps of 0.5.",
  "Gebruik 1 tot 56 schakelmomenten per week.": "Use 1 to 56 switches per week.",
  "Ongeldige dag.": "Invalid day.",
  "Ongeldige tijd.": "Invalid time.",
  "Dubbel schakelmoment.": "Duplicate switch.",
  "Houd minstens 10 minuten tussen twee momenten.": "Leave at least 10 minutes between switches.",
  "Het schema is elders gewijzigd. Herlaad eerst de pagina.": "Schedule changed elsewhere. Reload the page first.",
  "Ongeldige kamer.": "Invalid room.",
  "Kies 5 tot 22 °C.": "Choose 5 to 22 °C.",
  "Gebruik één tot acht schakelmomenten per dag.": "Use one to eight switches per day.",
  "Controller is niet actief.": "Controller inactive.",
  "Gelijktijdige wijziging. Herlaad eerst de pagina.": "Concurrent change. Reload the page first.",
  "Controleer de actuele temperatuur en herlaad de pagina.": "Check the current temperature and reload the page.",
  "Instellingen zijn gewijzigd. Herlaad eerst.": "Settings changed. Reload first.",
  "Controleer de gekozen sensoren.": "Check the selected sensors."
};
function failure(t,e,fallback){
 const message=e && e.message;
 return Object.prototype.hasOwnProperty.call(errors,message)?t(errors[message],message):fallback;
}
function makeLabels(lang){
 const t=lang==="nl"?dutch:english;
const days=[t("Monday","Maandag"),t("Tuesday","Dinsdag"),t("Wednesday","Woensdag"),t("Thursday","Donderdag"),t("Friday","Vrijdag"),t("Saturday","Zaterdag"),t("Sunday","Zondag")];
const deg=v=>String(v).replace(".",t(".",","))+"°";
 return {t,days,deg};
}
const languages={en:makeLabels("en"),nl:makeLabels("nl")};
const labels=lang=>languages[lang]||languages.en;
const esc=s=>String(s).replace(/[&<>"]/g,c=>"&#"+c.charCodeAt(0)+";");
const fmt=m=>[Math.floor(m/60),m%60].map(n=>String(n).padStart(2,"0")).join(":");
const min=s=>+s.slice(0,2)*60+ +s.slice(3);

const clone=x=>JSON.parse(JSON.stringify(x));
const color=v=>v<=5?"#446782":v<=13?"#107e86":v<=16?"#2c78ab":v<=18?"#ad611c":v<=20?"#bd4927":"#a32e42";
const pct=m=>m/14.4+"%";
const style=`
:host{display:block;height:100%;overflow:auto;background:var(--primary-background-color);color:var(--primary-text-color);font:15px/1.4 system-ui}
*{box-sizing:border-box}main{max-width:1090px;margin:auto;padding:20px 24px 80px}
header,.bar,.actions,.fields,.line{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
header{height:60px;padding:0 12px;background:var(--card-background-color);border-bottom:1px solid var(--divider-color)}
header b{font-size:18px}a{margin-left:auto;color:var(--primary-color);text-decoration:none}
button,select,input{font:inherit;background:var(--card-background-color);color:inherit;border:1px solid var(--divider-color);border-radius:11px;padding:10px 13px;min-height:43px;cursor:pointer}
button:disabled,input:disabled{opacity:.42;cursor:default}button:hover:enabled{border-color:var(--primary-color)}
button:focus-visible,select:focus-visible,input:focus-visible{outline:3px solid #1299c3}
.save{background:#087568;color:white;font-weight:650;border-color:transparent}.ghost{border:0;background:transparent}
select{font-size:21px;font-weight:650}.bar{justify-content:space-between;margin-bottom:12px}
section{padding:18px;border:1px solid var(--divider-color);background:var(--card-background-color);border-radius:20px;margin-top:12px}
small,.hint{color:var(--secondary-text-color);font-size:13px}.hint{margin:8px 0}
.grid{display:grid;grid-template-columns:104px 1fr;gap:9px 10px;align-items:center}
.axis{display:flex;justify-content:space-between;font-size:12px;font-variant-numeric:tabular-nums;color:var(--secondary-text-color)}
.day{padding:5px;text-align:left;background:none;border:0;font-weight:550}
.day.active{color:var(--primary-color);font-weight:750}.short{display:none}
.track{height:48px;position:relative;border-radius:10px;isolation:isolate}
.blk,.edge{position:absolute;height:100%;min-height:0;padding:0;border:0;border-radius:0;color:white;touch-action:none;user-select:none;overflow:hidden;font-weight:600;white-space:nowrap;box-shadow:inset 1px 0 #ffffff60}
.blk:first-child{border-radius:10px 0 0 10px}.blk.end{border-top-right-radius:10px;border-bottom-right-radius:10px}
.blk.sel{outline:2px solid var(--primary-text-color);outline-offset:2px;z-index:2;border-radius:7px}
.blk:hover{filter:brightness(1.13)}.edge{width:20px;transform:translateX(-50%);background:transparent;z-index:3;cursor:ew-resize;box-shadow:none;display:grid;place-items:center}
.edge:before{content:"";height:24px;width:6px;border-radius:9px;background:white;box-shadow:0 1px 5px #0006}
.track:after{content:"";position:absolute;inset:0;background:repeating-linear-gradient(90deg,transparent 0 calc(12.5% - 1px),#ffffff33 calc(12.5% - 1px) 12.5%);pointer-events:none;z-index:1}
h2{font-size:18px;margin:0}.fields{margin:12px 0;align-items:flex-end}.fields label{display:grid;gap:5px;font-size:13px}
input{width:110px;font-size:16px}input[type=number]{width:80px;text-align:center}.actions{gap:7px}.actions button{font-size:14px}
.list{display:flex;gap:7px;flex-wrap:wrap;margin:15px 0}.list button{border-left:6px solid var(--c);padding:7px 10px;font-size:14px}.list .active{box-shadow:0 0 0 2px var(--primary-color)}
.checks{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.checks label{padding:9px;border:1px solid var(--divider-color);border-radius:9px;display:flex;align-items:center;gap:6px}.checks input{width:20px;height:20px;min-height:0}
#msg{font-weight:600}#msg.err{color:var(--error-color)}.dirty{color:var(--primary-color)}
@media(max-width:670px){main{padding:12px 8px 80px}section{padding:12px}.grid{grid-template-columns:29px 1fr;gap:8px 5px}.short{display:inline}.long{display:none}.axis span:nth-child(even){display:none}.track{height:42px}.blk{font-size:12px}.edge{width:16px}.actions button{padding:8px}.fields{gap:7px}.fields input{width:92px}.fields input[type=number]{width:70px}header b{font-size:16px}.day{padding:1px}header{gap:4px}select{font-size:18px}}
`;
class EvohomeControllerWeek extends HTMLElement{
 constructor(){super();this.root=this.attachShadow({mode:"open"});this.d=(new Date().getDay()+6)%7;this.i=0;this.history=[];this.warn=e=>{if(this.dirty()||this.pending){e.preventDefault();e.returnValue=""}}}
 connectedCallback(){window.addEventListener("beforeunload",this.warn);if(this.data)this.draw()}
 disconnectedCallback(){window.removeEventListener("beforeunload",this.warn)}
 setConfig(config){this.card=true;this.style.height="auto";this.style.overflow="visible"}
 getCardSize(){return 15}
 showRole(){
 const {t}=labels(this.lang);
 const box=this.root.getElementById("role");
 if(!box||!this.h)return;
 const sw=Object.values(this.h.states).find(x=>x.entity_id.startsWith("switch.")&&x.attributes.lokaal_schema_actief!==undefined);
 const attrs=sw?sw.attributes:{};
 const text=attrs.regelaar==="EvoTouch"?t("EvoTouch is in control · the HA schedule is paused. Changes take effect when HA resumes control.","EvoTouch regelt · dit HA-schema is gepauzeerd. Wijzigingen gelden pas als HA weer regelt."):attrs.lokaal_schema_actief?t("Home Assistant is in control · local weekly schedule active","Home Assistant regelt · lokaal weekschema actief"):t("Local weekly schedule paused","Lokaal weekschema gepauzeerd");
 if(box.textContent!==text)box.textContent=text;
 }
 set hass(h){
 const changed=this.lang!==language(h);
 this.lang=language(h);this.h=h;
 if(changed&&this.data){
   const fields=["start","end","val"];
   const draft=this.pending&&fields.map(id=>this.root.getElementById(id).value);
   this.draw();
   if(draft){
     fields.forEach((id,i)=>this.root.getElementById(id).value=draft[i]);
     this.root.getElementById("val").oninput();
   }
 }
 this.showRole();
 if(!this.card&&location.pathname==="/evohome-schema"&&(h.panels||{})["evohome-lokaal"]){
   if(!this.redirecting){this.redirecting=true;location.replace("/evohome-lokaal/weekschema"+(location.hash==="#sensor"?"#sensor":""))}
   return
 }
 if(!this.started){this.started=true;this.load()}}
 async load(){
 const {t}=labels(this.lang);this.root.innerHTML=`<main>${t("Loading weekly schedule…","Weekprogramma laden…")}</main>`;try{this.reset(await this.h.callWS({type:"evohome_controller/week"}))}catch(e){this.root.textContent=failure(t,e,t("Loading failed","Laden mislukt"))}}
 reset(s){this.base=s;this.data=clone(s.plans);this.z=this.z||Object.keys(this.data).sort()[0];this.history=[];this.copy=null;this.draw()}
 dirty(){return !!this.base&&JSON.stringify(this.data)!==JSON.stringify(this.base.plans)}
 get plan(){return this.data[this.z].points}
 blocks(day){
 let a=this.plan.filter(p=>p.day===day).map(p=>({m:min(p.time),v:p.target}));
 if(a[0].m!==0)a.unshift({m:0,v:this.plan.filter(p=>p.day===(day+6)%7).slice(-1)[0].target,carry:true});
 return a.map((p,i)=>({...p,end:a[i+1]?a[i+1].m:1440}))
 }
 push(){if(this.history.length>=40)this.history.shift();this.history.push([clone(this.data),this.z,this.d,this.i])}
 note(s,err=false){let m=this.root.querySelector("#msg");m.textContent=s;m.className=err?"err":""}
 setDay(a,day=this.d){
 const points=a.filter(p=>!p.carry).map(p=>({day,time:fmt(p.m),target:p.v}));
 this.data[this.z].points=this.plan.filter(p=>p.day!==day).concat(points).sort((a,b)=>a.day-b.day||min(a.time)-min(b.time))
 }
 check(a){
 const {t}=labels(this.lang);
 if(a.filter(b=>!b.carry).length>8)return t("Up to eight switches per day.","Maximaal acht schakelmomenten per dag.");
 if(a.some((p,i)=>!Number.isInteger(p.m)||p.m<0||p.m>=1440||p.v<5||p.v>22||!Number.isInteger(p.v*2)||(i&&p.m-a[i-1].m<10)))return t("Choose 5–22 °C in half-degree steps and leave 10 minutes between switches.","Kies 5–22 °C in halve graden en laat 10 minuten tussen grenzen.");
 return ""
 }
 change(a,i=this.i){
 const err=this.check(a);if(err)return this.note(err,true);
 this.push();this.setDay(a);this.i=Math.max(0,i);this.draw()
 }
 track(d,a=this.blocks(d)){
 const {t,days,deg}=labels(this.lang);
 return a.map((p,i)=>`<button class="blk ${d===this.d&&i===this.i?"sel":""} ${p.end===1440?"end":""}" data-i="${i}" title="${days[d]} ${fmt(p.m)} – ${fmt(p.end)} · ${deg(p.v)}" style="left:${pct(p.m)};width:${pct(p.end-p.m)};background:${color(p.v)};cursor:${i&&i<a.length-1?"grab":"pointer"}">${p.end-p.m>=80?deg(p.v):""}</button>`).join("")+
 a.slice(1).map((p,i)=>`<button class="edge" aria-label="${t("Boundary","Grens")} ${days[d]} ${fmt(p.m)}" data-edge="${i+1}" style="left:${pct(p.m)}"></button>`).join("")
 }
 draw(){
 const {t,days,deg}=labels(this.lang);
 const r=this.root,d=this.d,z=this.z,a=this.blocks(d);this.i=Math.min(this.i,a.length-1);
 const i=this.i,b=a[i],zones=Object.keys(this.data).sort(),dirty=this.dirty();
 r.innerHTML=`<style>${style}</style>
 <header style="${this.card?"display:none":""}"><ha-menu-button></ha-menu-button><b>${t("Heating schedule","Verwarmingsschema")}</b><a href="/evohome-lokaal/kamers">${t("Rooms ↗","Kamers ↗")}</a></header>
 <main><div id="role" style="font-weight:600;margin-bottom:12px"></div><div class="bar"><select aria-label="${t("Room","Kamer")}" id="room">${zones.map(k=>`<option value="${k}" ${k===z?"selected":""}>${esc(this.data[k].name)}</option>`).join("")}</select>
 <div class="actions"><button id="undo" ${this.history.length?"":"disabled"}>${t("Undo","Ongedaan")}</button><button id="save" class="save" ${dirty?"":"disabled"}>${t("Save","Opslaan")}</button></div></div>
 <div id="msg" role="status" class="dirty">${dirty?t("Draft · unsaved changes","Concept · wijzigingen nog niet opgeslagen"):t("Drag the white handles or move an entire inner block. Tap a block to edit it.","Sleep de witte grepen of verplaats een heel binnenblok. Tik op een blok om het te bewerken.")}</div>
 <section><div class="grid"><small>${t("Day","Dag")}</small><div class="axis">${[0,3,6,9,12,15,18,21,24].map(h=>`<span>${String(h).padStart(2,"0")}:00</span>`).join("")}</div>
 ${days.map((name,j)=>`<button class="day ${j===d?"active":""}" data-day="${j}"><span class="long">${name}</span><span class="short">${name.slice(0,2)}</span></button><div class="track" data-d="${j}">${this.track(j)}</div>`).join("")}</div></section>
 <section><div class="bar"><h2>${days[d]} · ${esc(this.data[z].name)}</h2><strong id="readout">${fmt(b.m)} – ${fmt(b.end)} · ${deg(b.v)}</strong></div>
 <div class="list">${a.map((p,j)=>`<button class="${i===j?"active":""}" data-pick="${j}" style="--c:${color(p.v)}">${fmt(p.m)} · ${deg(p.v)}</button>`).join("")}</div>
 <div class="fields">
 <label>${t("From","Van")}<input id="start" type="time" value="${fmt(b.m)}" ${i?"":"disabled"}></label>
 <label>${t("Until","Tot")}<input id="end" type="${b.end===1440?"text":"time"}" value="${fmt(b.end)}" ${b.end===1440?"disabled":""}></label>
 <label>${t("Temperature °C","Graden °C")}<input id="val" type="number" step="0.5" min="5" max="22" value="${b.v}"></label>
 <button id="apply">${t("Apply","Toepassen")}</button></div>
 <div class="hint">${b.carry?t("This block continues from yesterday. Changing its temperature creates a switch at midnight.","Dit blok loopt door van gisteren. Een eigen temperatuur maakt een start om 00:00."):b.end===1440?t("This temperature continues until the next scheduled change.","Deze temperatuur loopt door tot de volgende geplande wijziging."):t("Off is 5 °C. Drag in 5-minute steps.","Uit is 5 °C. Sleep in stappen van 5 minuten.")}</div>
 <div class="actions"><button id="split" ${b.end-b.m<20?"disabled":""}>${t("＋ Split block","＋ Blok splitsen")}</button><button id="off">${t("Off · 5 °C","Uit · 5 °C")}</button><button id="remove" ${a.length===1?"disabled":""}>${t("Remove block","Blok verwijderen")}</button></div></section>
 <section><div class="actions"><button id="days">${t("Copy day","Dag kopiëren")}</button><button id="zones">${t("Copy week to rooms","Week naar kamers")}</button><button id="cancel" class="ghost" ${dirty?"":"disabled"}>${t("Discard draft","Concept wissen")}</button></div><div id="copy"></div></section><section><details id="sensors"><summary style="cursor:pointer;font-weight:600">${t("Set up EvoTouch sensor","EvoTouch-sensor instellen")}</summary><div id="sensor"></div></details></section></main>`;
 this.showRole();r.querySelector("ha-menu-button").hass=this.h;
 const $=id=>r.getElementById(id);
 const sensors=$("sensors");
 sensors.ontoggle=()=>{if(sensors.open)this.sensorBox()};
 if(this.firstSensor!==true&&location.hash==="#sensor"){this.firstSensor=true;sensors.open=true;sensors.scrollIntoView()}
 $("room").onchange=e=>{this.z=e.target.value;this.i=0;this.draw()};
 r.querySelectorAll("[data-day]").forEach(el=>el.onclick=()=>{this.d=+el.dataset.day;this.i=0;this.draw()});
 r.querySelectorAll("[data-pick]").forEach(el=>el.onclick=()=>{this.i=+el.dataset.pick;this.draw()});
 r.querySelectorAll(".track").forEach(el=>this.bindTrack(el));
 this.pending=false;for(const id of ["start","end","val"])$(id).oninput=()=>{this.pending=true;$("save").disabled=false;$("cancel").disabled=false;this.note(t("Choose Apply to update the draft or Save to use it for heating.","Kies Toepassen voor het concept of Opslaan voor de regeling."))};
 $("apply").onclick=()=>this.apply();
 $("off").onclick=()=>{$("val").value=5;this.apply()};
 $("split").onclick=()=>{a.splice(i+1,0,{m:Math.round((b.m+b.end)/10)*5,v:b.v});this.change(a,i+1)};
 $("remove").onclick=()=>{a.splice(i,1);if(!i){a[0].m=0;delete a[0].carry}if(a.length===1)delete a[0].carry;this.change(a,i-1)};
 $("undo").onclick=()=>{[this.data,this.z,this.d,this.i]=this.history.pop();this.draw()};
 $("cancel").onclick=()=>{if(confirm(t("Discard all unsaved changes?","Alle niet-opgeslagen wijzigingen wissen?")))this.reset(this.base)};
 $("days").onclick=()=>this.copyMenu(false);$("zones").onclick=()=>this.copyMenu(true);
 $("save").onclick=()=>this.save()
 }
 apply(){
 const {t}=labels(this.lang);
 const a=this.blocks(this.d),i=this.i,p=a[i],get=id=>this.root.getElementById(id).value;
 if(!get("start")||!get("end")||!get("val"))return this.note(t("Enter both times.","Vul beide tijden in."),true);
 if(i)p.m=min(get("start"));if(a[i+1])a[i+1].m=min(get("end"));
 if(p.v!==+get("val")){p.v=+get("val");delete p.carry}
 if(this.check(a)){this.note(this.check(a),true);return false}this.change(a);return true
 }
 bindTrack(el){
 const {days,deg}=labels(this.lang);
 const d=+el.dataset.d;
 el.onclick=e=>{if(e.detail!==0)return;this.d=d;this.i=+(e.target.dataset.i||e.target.dataset.edge||0);this.draw()};
 el.onpointerdown=e=>{
 if(!e.isPrimary||e.button!==0)return;
 const edge=e.target.dataset.edge,i=+(edge||e.target.dataset.i);
 if(!Number.isInteger(i))return;
 const start=e.clientX,scale=1440/el.getBoundingClientRect().width,src=this.blocks(d);
 this.d=d;this.i=i;el.setPointerCapture(e.pointerId);
 let current=src;
 el.onpointermove=ev=>{
 const a=clone(src),move=Math.round((ev.clientX-start)*scale/5)*5;
 if(edge===undefined&&(!i||!a[i+1]))return;
 const dx=Math.max(a[i-1].m+10-a[i].m,Math.min(move,edge===undefined?a[i+1].end-10-a[i].end:a[i].end-10-a[i].m));
 a[i].m+=dx;if(edge===undefined)a[i+1].m+=dx;
 a.forEach((p,j)=>p.end=a[j+1]?a[j+1].m:1440);current=a;
 el.innerHTML=this.track(d,a);
 this.root.getElementById("msg").textContent=days[d]+" · "+fmt(a[i].m)+" – "+fmt(a[i].end)+" · "+deg(a[i].v)
 };
 el.onpointercancel=()=>this.draw();
 el.onpointerup=()=>{if(current[i].m!==src[i].m)this.change(current);else this.draw()}
 }
 }
 copyMenu(week){
 const {t,days}=labels(this.lang);
 const dest=week?Object.keys(this.data).sort().filter(k=>k!==this.z).map(k=>[k,this.data[k].name]):days.map((n,j)=>[j,n]).filter(([j])=>j!==this.d);
 const box=this.root.getElementById("copy");
 box.innerHTML=`<p>${t("Copy ","")}${week?t("week for ","Week van ")+esc(this.data[this.z].name):days[this.d]}${t(" to"," kopiëren naar")}</p><div class="actions">${(week?[t("All rooms","Alle kamers")]:[t("All days","Alle dagen"),t("Mon – Fri","Ma – vr"),t("Sat + Sun","Za + zo")]).map((n,i)=>`<button data-group="${i}">${n}</button>`).join("")}</div><div class="checks">${dest.map(([k,n])=>`<label><input type="checkbox" value="${k}">${esc(n)}</label>`).join("")}</div><button class="save">${t("Copy to draft","Kopiëren naar concept")}</button>`;
 const inputs=[...box.querySelectorAll("input")];
 box.querySelectorAll("[data-group]").forEach(b=>b.onclick=()=>inputs.forEach(c=>c.checked=b.dataset.group==="0"||(b.dataset.group==="1"?+c.value<5:+c.value>=5)));
 box.querySelector(".save").onclick=()=>{
 const picks=inputs.filter(c=>c.checked).map(c=>c.value);if(!picks.length)return;
 const blocks=this.blocks(this.d);
 if(!week&&blocks[0].carry&&blocks.length>8)return this.note(t("Make room for another switch at midnight.","Maak ruimte voor een extra start om middernacht."),true);
 this.push();
 if(week)picks.forEach(k=>this.data[k].points=clone(this.plan));
 else{delete blocks[0].carry;picks.forEach(k=>this.setDay(blocks,+k))}
 this.draw();this.note(t("Copied to ","Gekopieerd naar ")+picks.length+" "+(week?t("room(s)","kamer(s)"):t("day(s)","dag(en)"))+t(". Choose Save to confirm.",". Kies Opslaan om te bevestigen."))
 };
 box.scrollIntoView({block:"nearest"})
 }
 async sensorBox(){
 const {t}=labels(this.lang);
 const box=this.root.getElementById("sensor");
 box.innerHTML=`<p>${t("Loading sensor…","Sensor laden…")}</p>`;
 try{
 const {zone,sensor}=await this.h.callWS({type:"evohome_controller/sensor"});
 const rows=Object.values(this.h.states).filter(x=>x.entity_id.startsWith("sensor.")&&x.attributes.device_class==="temperature"&&x.attributes.unit_of_measurement==="°C"&&Number.isFinite(Number(x.state))&&+x.state>=-5&&+x.state<=40);
 const label=x=>x.attributes.friendly_name||x.entity_id;
 rows.sort((a,b)=>label(a).localeCompare(label(b),this.lang));
 box.innerHTML=`<p>${t("Replacement for EvoTouch in ","Vervanging van de EvoTouch in ")}<b>${esc(zone)}</b></p><div class="hint">${t("Active sensor · ","Actieve sensor · ")}${esc(sensor)}</div><select style="width:100%;font-size:15px;margin-bottom:12px" aria-label="${t("Temperature sensor","Temperatuursensor")}"><option value="">${t("Choose a temperature reading","Kies een temperatuurmeting")}</option>${rows.map(x=>`<option value="${esc(x.entity_id)}" ${x.entity_id===sensor?"selected":""}>${esc(label(x))} · ${esc(x.state)} °C · ${esc(x.entity_id)}</option>`).join("")}</select><button disabled>${t("Change sensor","Sensor wijzigen")}</button><p role="status"></p>`;
 const sel=box.querySelector("select"),btn=box.querySelector("button");
 sel.onchange=()=>btn.disabled=!sel.value||sel.value===sensor;
 btn.onclick=async()=>{
 if(!confirm(t("Change the temperature sensor for ","Temperatuursensor voor ")+zone+t(" now to "," direct wijzigen naar ")+sel.value+"?"))return;
 btn.disabled=true;
 try{await this.h.callWS({type:"evohome_controller/sensor",sensor:sel.value,previous:sensor});await this.sensorBox()}
 catch(e){btn.disabled=false;box.querySelector("[role=status]").textContent=failure(t,e,t("Change failed","Wijziging mislukt"))}
 }
 }catch(e){box.textContent=failure(t,e,t("Sensor unavailable","Sensor niet beschikbaar"))}
 }
 async save(){
 const {t}=labels(this.lang);
 if(this.pending&&!this.apply())return;
 const changes={};
 for(const [z,p] of Object.entries(this.data))if(JSON.stringify(p)!==JSON.stringify(this.base.plans[z]))changes[z]=p.points;
 if(!Object.keys(changes).length)return;
 const main=this.root.querySelector("main");main.inert=true;
 try{
 const result=await this.h.callWS({type:"evohome_controller/week",revision:this.base.revision,changes});
 this.reset(result);this.note(t("Saved · ","Opgeslagen · ")+Object.keys(changes).map(z=>this.data[z].name).join(", "))
 }catch(err){main.inert=false;this.note(failure(t,err,t("Save failed.","Opslaan mislukt.")),true)}
 }
}
if(!customElements.get("evohome-controller-week"))customElements.define("evohome-controller-week",EvohomeControllerWeek);

class EquipmentCard extends HTMLElement {
 constructor(){super();this.r=this.attachShadow({mode:"open"})}
 setConfig(c){this.cfg=c}
 getCardSize(){return 4}
 set hass(h){
  const changed=this.lang!==language(h);
  this.lang=language(h);this.h=h;
  if(changed&&this.model&&!this.compact)this.draw();
  if(!this.loaded||changed&&!this.model&&!(h.user||{}).is_admin){this.loaded=true;this.load()}
  else if(this.model&&this.compact)this.readings()
 }
 async load(){
 const {t}=labels(this.lang);
  if(!(this.h.user||{}).is_admin){this.r.textContent=this.compact?"":t("Settings are available to administrators.","Instellingen zijn beschikbaar voor beheerders.");return}
  try{
   this.model=await this.h.callWS({type:"evohome_controller/equipment"});
   const m=this.model;
   this.windows=clone(m.settings.windows||{});
   this.meters={...m.suggested,...m.settings.meters};
   if(this.compact)this.readings();else this.draw()
  }catch(e){this.r.textContent=failure(t,e,t("Settings unavailable","Instellingen niet beschikbaar"))}
 }
 readings(){
 const {t}=labels(this.lang);
  const m=this.model;
  const rows=Object.entries(this.meters).filter(([k,id])=>id&&this.h.states[id]).map(([k,id])=>{
   const s=this.h.states[id];
   return `<div class="bar"><span>${esc(this.slot(k))}</span><b>${esc(this.value(s))}</b></div>`
  });
  const open=Object.values(this.h.states).filter(x=>x.entity_id.startsWith("climate.")&&(x.attributes.open_bronnen||[]).length).map(x=>esc(x.attributes.friendly_name));
  if(open.length)rows.unshift(`<div>${t("Window open · ","Raam open · ")}${open.join(", ")}</div>`);
  const html=rows.length?`<style>${style}:host{height:auto}section{margin:0}.bar:last-child{margin:0}</style><section>${rows.join("")}</section>`:"";
  if(html!==this.previous){this.r.innerHTML=html;this.previous=html}
 }
 slot(k){
 const {t}=labels(this.lang);
 const names={phase:t("Boiler status","Ketelstatus"),power:t("Burner power","Brandervermogen"),
  supply:t("Flow","Aanvoer"),return:t("Return","Retour"),pump:t("Pump speed","Pompsnelheid")};
 return names[k]||this.model.slots[k]
 }
 value(s){
 const {t}=labels(this.lang);return !s||["unknown","unavailable"].includes(s.state)?t("No reading","Geen meting"):this.h.formatEntityState?this.h.formatEntityState(s):s.state+" "+(s.attributes.unit_of_measurement||"")}
 label(id){const s=this.h.states[id];return (s&&s.attributes.friendly_name||id)+" · "+this.value(s)}
 draw(){
 const {t}=labels(this.lang);
 const m=this.model;
 const binary=Object.keys(this.h.states).filter(k=>/^(binary_sensor|input_boolean)\./.test(k)&&!this.h.states[k].attributes.bronnen&&!/^binary_sensor\.(trv_04_|evotouch_)/.test(k));
 const meters=Object.keys(this.h.states).filter(k=>/^(binary_sensor|sensor)\./.test(k));
 const options=(ids,selected)=>[...new Set([selected,...ids])].filter(Boolean).map(id=>`<option value="${esc(id)}" ${id===selected?"selected":""}>${esc(this.label(id))} · ${esc(id)}</option>`).join("");
 this.r.innerHTML=`<style>${style}:host{height:auto;overflow:visible}main{max-width:900px}select{font-size:14px;max-width:100%;width:100%;min-width:0}summary{cursor:pointer;padding:12px 0;font-weight:650}details{border-bottom:1px solid var(--divider-color)}.meter{display:grid;grid-template-columns:150px minmax(0,1fr);align-items:center;margin:10px 0}.row{display:flex;align-items:center;gap:8px;margin:6px 0}.row select{flex:1}.row span{flex:1;overflow-wrap:anywhere}#foot{position:sticky;bottom:0;background:var(--card-background-color);padding:12px;box-shadow:0 -1px 5px #0001;border-radius:12px;margin:12px 0}@media(max-width:600px){.meter{grid-template-columns:1fr;gap:4px}}</style>
 <main><h2>Evohome Controller</h2>
 <section><h2>${t("Window contacts","Raamcontacten")}</h2>
 <p class="hint">${t("HR92 valves are linked automatically. An open window holds the room at 5 °C while HA is in control. For external contacts, on means open. Unknown states do not count as open.","De HR92’s zijn automatisch gekoppeld. Eén open raam pauzeert de kamer op 5 °C zolang HA regelt. Bij externe contacten betekent aan dat het raam openstaat. Onbekende standen tellen niet als open.")}</p>
 ${Object.keys(m.names).sort().map(z=>{
 const heads=Object.keys(m.heads).filter(k=>m.heads[k]===z);
 const selected=this.windows[z]||[];
 const hints=m.hints[z]||[];
 return `<details data-z="${z}"><summary>${esc(m.names[z])} · ${heads.length} HR92 · ${selected.length} extra</summary>
 ${heads.map(id=>`<div class="hint">HR92 · ${esc(id)}</div>`).join("")}
 ${selected.map(id=>`<div class="row"><span>${esc(this.label(id))}</span><button data-remove="${esc(id)}">${t("Remove","Verwijder")}</button></div>`).join("")}
 ${hints.length?`<p>${t("Suggestion · ","Suggestie · ")}${hints.map(id=>esc(this.label(id))).join(", ")}</p>`:""}
 <div class="row"><select aria-label="Contact ${esc(m.names[z])}"><option value="">${t("Choose an extra contact","Extra contact kiezen")}</option>${options([...hints,...binary].filter(id=>!selected.includes(id)),"")}</select><button data-add>${t("Add","Toevoegen")}</button></div></details>`
 }).join("")}</section>
 <section><h2>${t("Boiler and readings","Ketel en metingen")}</h2><p class="hint">${t("Optional, for display only. A sensor is suggested when there is a single clear match. Choose None to hide a reading.","Optioneel, alleen voor weergave. Bij één duidelijke overeenkomst wordt de sensor voorgesteld. Kies Geen om de meting te verbergen.")}</p>
 ${Object.keys(m.slots).map(k=>`<label class="meter">${esc(this.slot(k))}<select data-meter="${k}"><option value="">${t("None","Geen")}</option>${options([],this.meters[k])}</select></label>`).join("")}</section>
 <div id="foot" class="bar"><span role="status"></span><button class="save">${t("Save settings","Instellingen opslaan")}</button></div></main>`;
 const $=s=>this.r.querySelector(s);
 for(const box of this.r.querySelectorAll("details")){
  const z=box.dataset.z;
  const change=list=>{this.windows[z]=list;this.draw();this.r.querySelector("[data-z="+CSS.escape(z)+"]").open=true;$("[role=status]").textContent=t("Unsaved changes","Nog niet opgeslagen")};
  box.querySelector("[data-add]").onclick=()=>{const id=box.querySelector("select").value;if(id)change([...(this.windows[z]||[]),id])};
  for(const btn of box.querySelectorAll("[data-remove]"))btn.onclick=()=>change(this.windows[z].filter(x=>x!==btn.dataset.remove));
 }
 for(const select of this.r.querySelectorAll("[data-meter]")){
  const k=select.dataset.meter;
  const populate=()=>{if(select.dataset.ready)return;select.dataset.ready="1";select.innerHTML=`<option value="">${t("None","Geen")}</option>`+options(meters,this.meters[k])};
  select.onpointerdown=select.onfocus=populate;
  select.onchange=()=>{this.meters[k]=select.value;$("[role=status]").textContent=t("Unsaved changes","Nog niet opgeslagen")}
 }
 $(".save").onclick=async()=>{
  $("main").inert=true;
  try{
   this.model=await this.h.callWS({type:"evohome_controller/equipment",revision:m.revision,settings:{windows:this.windows,meters:this.meters}});
   this.draw();$("[role=status]").textContent=t("Saved","Opgeslagen")
  }catch(e){$("main").inert=false;$("[role=status]").textContent=failure(t,e,t("Save failed","Opslaan mislukt"))}
 }
 }
}
class Extras extends EquipmentCard{get compact(){return true}}
if(!customElements.get("evohome-controller-settings"))customElements.define("evohome-controller-settings",EquipmentCard);
if(!customElements.get("evohome-controller-extras"))customElements.define("evohome-controller-extras",Extras);

})();
