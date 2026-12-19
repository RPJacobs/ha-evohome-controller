
class EquipmentCard extends HTMLElement {
 constructor(){super();this.r=this.attachShadow({mode:"open"})}
 setConfig(c){this.cfg=c}
 getCardSize(){return 4}
 set hass(h){
  this.h=h;
  if(!this.loaded){this.loaded=true;this.load()}
  else if(this.model&&this.compact)this.readings()
 }
 async load(){
  if(!this.h.user?.is_admin){this.r.textContent=this.compact?"":"Instellingen zijn beschikbaar voor beheerders.";return}
  try{
   this.model=await this.h.callWS({type:"evohome_controller/equipment"});
   const m=this.model;
   this.windows=clone(m.settings.windows||{});
   this.meters={...m.suggested,...m.settings.meters};
   if(this.compact)this.readings();else this.draw()
  }catch(e){this.r.textContent=e.message||"Instellingen niet beschikbaar"}
 }
 readings(){
  const m=this.model;
  const rows=Object.entries(this.meters).filter(([k,id])=>id&&this.h.states[id]).map(([k,id])=>{
   const s=this.h.states[id];
   return `<div class="bar"><span>${esc(m.slots[k])}</span><b>${esc(this.value(s))}</b></div>`
  });
  const open=Object.values(this.h.states).filter(x=>x.entity_id.startsWith("climate.")&&x.attributes.open_bronnen?.length).map(x=>esc(x.attributes.friendly_name));
  if(open.length)rows.unshift(`<div>Raam open · ${open.join(", ")}</div>`);
  const html=rows.length?`<style>${style}:host{height:auto}section{margin:0}.bar:last-child{margin:0}</style><section>${rows.join("")}</section>`:"";
  if(html!==this.previous){this.r.innerHTML=html;this.previous=html}
 }
 value(s){return !s||["unknown","unavailable"].includes(s.state)?"Geen meting":s.state+" "+(s.attributes.unit_of_measurement||"")}
 label(id){const s=this.h.states[id];return (s?.attributes.friendly_name||id)+" · "+this.value(s)}
 draw(){
 const m=this.model;
 const binary=Object.keys(this.h.states).filter(k=>/^(binary_sensor|input_boolean)\./.test(k)&&!this.h.states[k].attributes.bronnen&&!/^binary_sensor\.(trv_04_|evotouch_)/.test(k));
 const meters=Object.keys(this.h.states).filter(k=>/^(binary_sensor|sensor)\./.test(k));
 const options=(ids,selected)=>[...new Set([selected,...ids])].filter(Boolean).map(id=>`<option value="${esc(id)}" ${id===selected?"selected":""}>${esc(this.label(id))} · ${esc(id)}</option>`).join("");
 this.r.innerHTML=`<style>${style}:host{height:auto;overflow:visible}main{max-width:900px}select{font-size:14px;max-width:100%;width:100%;min-width:0}summary{cursor:pointer;padding:12px 0;font-weight:650}details{border-bottom:1px solid var(--divider-color)}.meter{display:grid;grid-template-columns:150px minmax(0,1fr);align-items:center;margin:10px 0}.row{display:flex;align-items:center;gap:8px;margin:6px 0}.row select{flex:1}.row span{flex:1;overflow-wrap:anywhere}#foot{position:sticky;bottom:0;background:var(--card-background-color);padding:12px;box-shadow:0 -1px 5px #0001;border-radius:12px;margin:12px 0}@media(max-width:600px){.meter{grid-template-columns:1fr;gap:4px}}</style>
 <main><h2>Evohome Controller</h2>
 <section><h2>Raamcontacten</h2>
 <p class="hint">De HR92’s zijn automatisch gekoppeld. Eén open raam pauzeert de kamer op 5 °C zolang HA regelt. Bij externe contacten betekent aan dat het raam openstaat. Onbekende standen tellen niet als open.</p>
 ${Object.keys(m.names).sort().map(z=>{
 const heads=Object.keys(m.heads).filter(k=>m.heads[k]===z);
 const selected=this.windows[z]||[];
 const hints=m.hints[z]||[];
 return `<details data-z="${z}"><summary>${esc(m.names[z])} · ${heads.length} HR92 · ${selected.length} extra</summary>
 ${heads.map(id=>`<div class="hint">HR92 · ${esc(id)}</div>`).join("")}
 ${selected.map(id=>`<div class="row"><span>${esc(this.label(id))}</span><button data-remove="${esc(id)}">Verwijder</button></div>`).join("")}
 ${hints.length?`<p>Suggestie · ${hints.map(id=>esc(this.label(id))).join(", ")}</p>`:""}
 <div class="row"><select aria-label="Contact ${esc(m.names[z])}"><option value="">Extra contact kiezen</option>${options([...hints,...binary].filter(id=>!selected.includes(id)),"")}</select><button data-add>Toevoegen</button></div></details>`
 }).join("")}</section>
 <section><h2>Ketel en metingen</h2><p class="hint">Optioneel, alleen voor weergave. Bij één duidelijke overeenkomst wordt de sensor voorgesteld. Kies Geen om de meting te verbergen.</p>
 ${Object.entries(m.slots).map(([k,label])=>`<label class="meter">${esc(label)}<select data-meter="${k}"><option value="">Geen</option>${options([],this.meters[k])}</select></label>`).join("")}</section>
 <div id="foot" class="bar"><span role="status"></span><button class="save">Instellingen opslaan</button></div></main>`;
 const $=s=>this.r.querySelector(s);
 for(const box of this.r.querySelectorAll("details")){
  const z=box.dataset.z;
  const change=list=>{this.windows[z]=list;this.draw();this.r.querySelector("[data-z="+CSS.escape(z)+"]").open=true;$("[role=status]").textContent="Nog niet opgeslagen"};
  box.querySelector("[data-add]").onclick=()=>{const id=box.querySelector("select").value;if(id)change([...(this.windows[z]||[]),id])};
  for(const btn of box.querySelectorAll("[data-remove]"))btn.onclick=()=>change(this.windows[z].filter(x=>x!==btn.dataset.remove));
 }
 for(const select of this.r.querySelectorAll("[data-meter]")){
  const k=select.dataset.meter;
  const populate=()=>{if(select.dataset.ready)return;select.dataset.ready="1";select.innerHTML="<option value=\"\">Geen</option>"+options(meters,this.meters[k])};
  select.onpointerdown=select.onfocus=populate;
  select.onchange=()=>{this.meters[k]=select.value;$("[role=status]").textContent="Nog niet opgeslagen"}
 }
 $(".save").onclick=async()=>{
  $("main").inert=true;
  try{
   this.model=await this.h.callWS({type:"evohome_controller/equipment",revision:m.revision,settings:{windows:this.windows,meters:this.meters}});
   this.draw();$("[role=status]").textContent="Opgeslagen"
  }catch(e){$("main").inert=false;$("[role=status]").textContent=e.message||"Opslaan mislukt"}
 }
 }
}
class Extras extends EquipmentCard{get compact(){return true}}
if(!customElements.get("evohome-controller-settings"))customElements.define("evohome-controller-settings",EquipmentCard);
if(!customElements.get("evohome-controller-extras"))customElements.define("evohome-controller-extras",Extras);
