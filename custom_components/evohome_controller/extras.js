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
const labels=lang=>({t:lang==="nl"?dutch:english});
const esc=s=>String(s).replace(/[&<>"]/g,c=>"&#"+c.charCodeAt(0)+";");
const clone=x=>JSON.parse(JSON.stringify(x));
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
