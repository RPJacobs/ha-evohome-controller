const path="evohome_controller/rooms";
const days=["Ma","Di","Wo","Do","Vr","Za","Zo"];
const esc=s=>String(s==null?"":s).replace(/[&<>"']/g,x=>"&#"+x.charCodeAt(0)+";");
const fmt=(n,d=1)=>n==null?"—":Number(n).toLocaleString("nl-NL",{minimumFractionDigits:d,maximumFractionDigits:d});
const deg=n=>n==null?"—":fmt(n)+"°";
const pct=n=>n==null?"—":fmt(n,0)+"%";
const isZoneZero=k=>k==="00";
const status=p=>({fresh:"actueel",stale:"verouderd",invalid:"ongeldig",missing:"ontbreekt"}[p.status]||"onbekend");
const age=p=>p.age_s==null?status(p):status(p)+" · "+(p.age_s<60?p.age_s+" s":Math.floor(p.age_s/60)+" min")+" geleden";
const signed=n=>(n>0?"+":"")+fmt(n,2)+" °C";
const reading=p=>p.status==="fresh"?fmt(p.value,2)+" °C":"—";
const roomReading=z=>`<b>${deg(z.temp)}</b> gemeten · ${deg(z.target)} RF-doel`;
function diagnostics(s){
 const rooms=Object.values(s.rooms), total=rooms.length;
 const count=fn=>rooms.filter(fn).length;
 const measured=count(z=>z.sensors && z.sensors.primary.status==="fresh");
 const targets=count(z=>z.sensors && z.sensors.target.status==="fresh");
 const problems=[];
 if(!total)problems.push("Geen zones ontvangen. Controleer het actieve RAMSES-pakketlog.");
 for(const [field,label] of [["primary","Temperatuur"],["target","RF-doel"]]){
  for(const z of rooms){
   const point=z.sensors && z.sensors[field];
   if(point && point.status!=="fresh")problems.push(z.name+" · "+label+" "+age(point)+". Controleer de laatste RF-melding.");
  }
 }
 for(const z of rooms){
  if(z.plan.active && z.automatic_rf===false)problems.push(z.name+" · Weekplanning wacht op een actuele automatische RF-modus en een overeenstemmend RF-doel.");
  if(z.controls && (z.controls.boost || z.controls.reset))problems.push(z.name+" · "+[...new Set([z.controls.boost,z.controls.reset].filter(Boolean))].join(" "));
  if(z.command && z.command.status==="unconfirmed")problems.push(z.name+" · Controleer modus en doel. Binnen vijf minuten is geen passende RF-terugmelding gezien.");
 }
 if(s.floor==null)problems.push("Geen actuele HCE80-vraag. Controleer de ontvangst van de verdeler.");
 if(s.relay==null)problems.push("Geen actuele BDR91-stand. Controleer de ontvangst van het relais.");
 if(!s.virtual)problems.push("Geen actuele stap van de lokale regelkern beschikbaar.");
 const quality=count(z=>z.sensors)>0
  ? measured+"/"+total+" actuele primaire temperaturen · "+targets+"/"+total+" actuele RF-doelen"
  : "Geen bronkwaliteit beschikbaar.";
 return `<details class="box space"><summary>Datakwaliteit en storingen · ${problems.length} aandachtspunten</summary>
 <p>${quality}</p>
 ${problems.length?"<ul>"+problems.map(p=>"<li>"+esc(p)+"</li>").join("")+"</ul>":""}</details>`
}
function feedback(command,clock){
 if(!command)return "";
 const label=command.target==null?"Programmaherstel":"Tijdelijk "+deg(command.target)+" · "+fmt(command.minutes,0)+" min";
 const state={waiting:"Wacht op nieuwe RF-terugmelding",observed:"Gevraagde toestand via RF waargenomen",unconfirmed:"Geen passende RF-terugmelding binnen vijf minuten"};
 return esc(clock(command.at)+" · "+label+" · "+(state[command.status]||"Onbekend"))
}
const heatReason={transport:"Simulatietransport onderbroken",idle:"Geen kamervraag",unknown:"Onvolledige kamermetingen",emitter:"Wacht op aanwijzing voor warmteafgifte",warmup:"Eerste uur wordt opgebouwd",bundle:"Kamervragen verzamelen",rest:"Minimumrust loopt",limit:"Drie starts in het afgelopen uur",running:"Virtuele warmte aan"};
function virtualSummary(v,clock){
 if(!v)return "";
 const count=Object.values(v.zones).filter(z=>z.call).length;
 const sim=v.simulation;
 const adapters=sim?`<p class="small space">Laatste simulatiestap ${clock(v.at)} · Zones met HR92-proefdoel ${Object.keys(sim.hr92).length} · HCE80 alleen uitgelezen · BDR91-proef geblokkeerd zonder bewijs van doorstroming</p>`:"";
 return `<h2>Virtuele warmteregeling</h2><section class="box"><h3>${esc(heatReason[v.reason])}</h3><p>${count} vragende kamers · ${fmt(v.starts,0)} van 3 starts in het afgelopen uur</p><p class="small">Simulatie zonder sturing · actuele positieve HCE80-vraag: ${v.floor_request?"ja":"geen aanwijzing"}</p>${adapters}</section>`
}
function zoneHeat(v,key){
 const zone=v&&v.zones[key];
 if(!zone)return "";
 const response=zone.response_c==null?"Onvoldoende metingen tijdens deze virtuele cyclus":"Gemeten temperatuurverandering tijdens de virtuele cyclus: "+signed(zone.response_c);
 const source={week:"lokaal weekprogramma",rf:"RF-doel",override:"gemelde zone-instelling",unknown:"wacht op RF-modus en doel"}[zone.target_source];
 return `<h3>Virtuele warmtevraag</h3><p>${zone.call==null?"Onbekend":zone.call?"Ja":"Nee"} · simulatiedoel ${deg(zone.target)}${source?" · "+source:""}</p><p class="small">${zone.head_request?"Recente positieve knopvraag":"Geen recente positieve knopvraag"} · waterdoorstroming onbekend</p><p class="small">${response}</p>`
}
function sensors(s){
 if(!s)return "";
 const p=s.primary, shadow=s.shadow;
 const entries=[...s.rf,...s.ha].map(point=>{
  const diff=point.delta==null?"":' · verschil '+signed(point.delta);
  const link=point.link==="3150"?"via knopvraag":point.link==="match"?"waarschijnlijke koppeling":"alleen vergelijking";
  const details=point.pairs?'<p class="small">'+point.pairs+' paren · geschatte correctie '+signed(point.offset)+' · P90-fout '+fmt(point.p90,2)+' °C'+(point.echo?" · mogelijk dezelfde voeler":"")+'</p>':"";
  const trial=point.link?'<p class="small">'+(point.calibrated==null?"Onvoldoende actuele of betrouwbare metingen":"Na proefcorrectie "+fmt(point.calibrated,2)+" °C")+'</p>':"";
  return '<div class="space"><b>'+esc(point.source)+'</b> · '+reading(point)+'<p class="small">'+link+' · '+age(point)+diff+'</p>'+details+trial+'</div>'
 }).join("");
 const outcome=shadow.conflict?"Bronnen spreken elkaar tegen":shadow.value==null?"Geen bruikbare temperatuur":(shadow.fallback?"Reservebron ":"")+esc(shadow.source)+" · "+fmt(shadow.value,2)+" °C";
 return '<h3>Temperatuurbronnen</h3><p>'+esc(p.source)+' · 30C9 '+esc(p.verb||"")+' · '+reading(p)+'</p><p class="small">RF-ontvangst '+age(p)+' · RF-doel '+age(s.target)+'</p>'+entries+
 (p.internal?'<p class="small space">Netatmo en AWTRIX tellen alleen mee ter vergelijking. Leeftijd bij HA is die van de melding.</p>':!entries?'<p class="small">Geen eenduidig gekoppelde RF-bron.</p>':"")+
 '<p class="info">Schaduwproef · '+outcome+'</p><p class="small">Correcties en reservebronnen hebben geen invloed op de bediening.</p>'
}
const mode=z=>({0:"Automatisch",1:"Tot volgende wijziging",2:"Permanent",3:"Aftellen",4:"Tijdelijk"}[z.mode]||"Modus onbekend");
const zoneZero=z=>{
 const t=z.temp,g=z.target;
 const angle=v=>-130+260*Math.max(0,Math.min(1,(v-5)/25));
 const point=(v,r)=>[170+Math.sin(angle(v)*Math.PI/180)*r,150-Math.cos(angle(v)*Math.PI/180)*r];
 const arc=v=>'M '+point(5,105).join(' ')+' A 105 105 0 '+(angle(v)>50?1:0)+' 1 '+point(v,105).join(' ');
 return `<section class="box dial"><div class="between"><h3>Zone 00</h3><small>EvoTouch · ${z.sensors?age(z.sensors.primary):"interne voeler"}</small></div>
 <svg viewBox="0 0 340 251" role="img" aria-label="Zone 00 ${deg(t)}, doel ${deg(g)}">
 <defs><linearGradient id="warm"><stop stop-color="#81c6d3"/><stop offset=".46" stop-color="#ddb48b"/><stop offset="1" stop-color="#c77559"/></linearGradient></defs>
 <circle cx="170" cy="150" r="95" stroke="#36343a" stroke-width="4" fill="none"/>
 <circle cx="170" cy="150" r="84" stroke="#75543e" fill="#211e1d"/>
 ${Array.from({length:101},(_,i)=>`<path transform="rotate(${angle(5+i/4)} 170 150)" d="M170 36v-${i%20===0?15:i%4===0?11:7}" stroke="${i<27?'#76afb9':i>77?'#be7a67':'#928c88'}" stroke-width="${i%4?1.3:2.2}"/>`).join('')}
 ${[5,10,15,20,25,30].map(v=>{const [x,y]=point(v,141);return `<text x="${x}" y="${y+5}">${v}°</text>`}).join('')}
 <path d="${arc(30)}" fill="none" stroke="#413c39" stroke-width="5"/>
 ${t==null?'':`<path d="${arc(t)}" fill="none" stroke="url(#warm)" stroke-width="5" stroke-linecap="round"/><circle cx="${point(t,105)[0]}" cy="${point(t,105)[1]}" r="7" stroke="#bd936c" stroke-width="3" fill="#fff5eb"/>`}
 ${g==null?'':`<path transform="rotate(${angle(g)} 170 150)" d="M164 39h12l-6 10z" fill="#f3bf83"/>`}
 <text x="170" y="115" class="caption">ACTUEEL</text><text x="170" y="164" class="reading">${fmt(t)}<tspan font-size="18" dy="-15"> °C</tspan></text>
 <text x="170" y="197" class="target">Doel ${deg(g)}</text></svg></section>`
};
const css=`
:host{display:block;color:var(--primary-text-color,#202825);background:var(--primary-background-color,#f3f5f4);height:100%;overflow:auto;font:15px/1.5 system-ui;--card:var(--card-background-color,#fff);--line:var(--divider-color,#d7e1dc);--muted:var(--secondary-text-color,#65736d);--accent:#116d62}
*{box-sizing:border-box}main{max-width:1180px;margin:auto;padding:20px clamp(14px,3vw,40px) 65px}
h1,h2,h3,p{margin:0}h1{font-size:clamp(25px,4vw,36px);letter-spacing:-1px}h2{font-size:20px;margin:22px 0 10px}h3{font-size:16px}
button,input,select{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 13px;min-height:43px}button{cursor:pointer;font-weight:600}button:hover,button:focus-visible{border-color:#149885;outline:1px solid #149885}button:disabled{opacity:.55;cursor:default}
.primary{color:white;background:var(--accent);border-color:transparent}.row,.top,.between{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.between,.top{justify-content:space-between}
.small,small{font-size:13px;color:var(--muted)}.kicker{letter-spacing:1.6px;font-size:11px;font-weight:700;text-transform:uppercase}
.status-cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:16px}
.status-cards strong{display:block;font-size:26px;font-variant-numeric:tabular-nums}
.top h1{font-size:24px;line-height:1.2;letter-spacing:normal}
.rooms{display:grid;grid-template-columns:repeat(auto-fit,minmax(228px,1fr));gap:12px}
.box,.room{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px}
.room{text-align:left;font-weight:400;display:block;width:100%}.temp{font-size:32px;font-weight:600;letter-spacing:-1px;font-variant-numeric:tabular-nums}.badge{display:inline-block;font-size:12px;font-weight:600;border-radius:7px;padding:4px 8px;background:#dcefe9;color:#125344}.warm{background:#ffead1;color:#8b4712}.dim{background:var(--primary-background-color);color:var(--muted)}
.track{margin:9px 0 12px;height:5px;border-radius:6px;position:relative;background:var(--line)}.track i{display:block;height:100%;background:#41a79a;border-radius:6px}.track b{position:absolute;background:currentColor;top:-3px;height:11px;width:2px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}.event{display:grid;grid-template-columns:90px 70px 1fr;gap:8px;align-items:center;border-bottom:1px solid var(--line);padding:9px 0}.event:last-child{border:0}.space{margin-top:14px}.info{border-left:4px solid #429f92;padding:10px 14px;background:var(--card);margin-top:14px}.err{border-color:#c46130}
dialog{background:var(--card);color:inherit;border:1px solid var(--line);border-radius:20px;width:min(620px,96%);max-height:90vh;padding:20px}dialog::backdrop{background:#061f2599}dialog h2{margin:0}label{display:flex;flex-direction:column;gap:4px}select,input{max-width:100%}.slot{display:grid;grid-template-columns:1fr 1fr 48px;gap:8px;margin:7px 0}.day{padding:7px;min-width:36px;flex:1}.bottom{align-items:flex-end}.thin{border-top:1px solid var(--line);margin:18px 0}.link{border:0;background:transparent;color:inherit;padding:5px}
@media(max-width:680px){.status-cards{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.status-cards .box{padding:12px}.grid{grid-template-columns:1fr}.rooms{grid-template-columns:1fr 1fr;gap:8px}.room{padding:11px}.row{gap:6px}.temp{font-size:26px}.event{font-size:13px;grid-template-columns:65px 42px 1fr}dialog{padding:14px}.day{min-width:30px;padding:4px}h3{font-size:14px}.status-cards strong{font-size:22px}}
summary{cursor:pointer;font-weight:600;padding:4px 0}details p{margin-top:8px}.box li+li{margin-top:6px}
.room,dialog,.box{overflow-wrap:anywhere}.dialog-head{position:sticky;top:0;z-index:1;background:var(--card);padding:8px 0;border-bottom:1px solid var(--line)}
.slot{grid-template-columns:minmax(0,1fr) minmax(0,1fr) 48px}.slot input{min-width:0;width:100%}
@media(max-width:680px){dialog{width:calc(100% - 12px);max-width:100%;max-height:94dvh;padding:0 12px 16px}.rooms{grid-template-columns:repeat(2,minmax(0,1fr))}.day{min-height:44px}.bottom label{flex:1;min-width:90px}.bottom .primary{width:100%}}

:host{color-scheme:dark;--card:#191a1e;--muted:#bcb9b7;--line:#323338;--accent:#90532f;color:#f8f4ee;background:radial-gradient(ellipse at 14% 0%,#281f19,transparent 58%),#101113;font:15px/1.48 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:1160px;padding-top:clamp(22px,4vw,60px)}
.top h1{font-size:clamp(26px,3vw,36px);letter-spacing:-.055em}
.top .link{color:#ebc294;padding:0;display:grid;place-items:center;min-width:36px}
.top .row{flex-wrap:nowrap}
.top button[data-a=refresh]{border-radius:14px;background:#28231f;color:#edc8a7;border-color:#514036}
.box,.room{border-radius:20px;background:linear-gradient(140deg,#1d1e22,#18191d)}
.overview{display:grid;grid-template-columns:1.23fr 1fr;gap:16px;margin-top:24px}
.dial{background:radial-gradient(ellipse at 50% 62%,#31251c,#1c1b1d 57%,#18191d);padding:21px 26px 8px;display:flex;flex-direction:column;justify-content:center}
.dial svg{width:100%;max-width:380px;margin:0 auto;display:block}
.dial text{fill:#bcb9b7;font-size:12px;text-anchor:middle;font-weight:500}
.dial .reading{fill:#fff8f1;font-size:46px;letter-spacing:-2px;font-weight:400}
.dial .target{fill:#f1c394;font-size:16px}
.dial .caption{font-size:10px;letter-spacing:2px}
.status-cards{margin:0;grid-template-columns:1fr 1fr;gap:14px}
.status-cards .box{display:flex;flex-direction:column;justify-content:center;gap:5px;padding:20px}
.status-cards small:first-child{color:#f7f1eb;font-size:15px;font-weight:600}
.status-cards strong{color:#edc195;font-size:32px;letter-spacing:-1px}
.status-cards .box:nth-child(2) strong,.status-cards .box:nth-child(3) strong{color:#a7dadd}
.track i{background:linear-gradient(90deg,#78b8c2,#edbc88)}
.track b{background:#fff}
.room .temp{font-weight:500;color:#fff4e8}
.room h3{color:#f4cba3}
button:hover,button:focus-visible{outline:1px solid #e8ba91;border-color:#e8ba91}
h2{letter-spacing:-.03em}
@media(max-width:820px){.overview{grid-template-columns:1fr}.dial svg{max-width:318px}.status-cards .box{padding:14px}.status-cards strong{font-size:25px}.status-cards{gap:9px}.dial{padding:16px 16px 3px}.status-cards small{font-size:12px}.top .row{gap:5px}.top button[data-a=refresh]{padding:6px 10px}.overview{margin-top:16px;gap:10px}}
@media(max-width:380px){.rooms{grid-template-columns:1fr}}
`;
class EvoLocal extends HTMLElement{
 constructor(){super();this.attachShadow({mode:"open"});this.root=this.shadowRoot;this.root.innerHTML='<style>'+css+'</style><main><div id="view">Metingen ophalen…</div><dialog></dialog></main>';this.d=this.root.querySelector("dialog");this.view=this.root.getElementById("view");this.root.addEventListener("click",e=>this.click(e));this.d.addEventListener("cancel",e=>{if(this.busy)e.preventDefault()})}
 set hass(h){this.h=h;if(this.isConnected&&!this.data)this.refresh()}
 connectedCallback(){this.refresh();this.timer=setInterval(()=>this.refresh(),30000)}
 disconnectedCallback(){clearInterval(this.timer)}
 clock(t,date=false){return t?new Date(t*1000).toLocaleString("nl-NL",{timeZone:this.data.timezone,hour:"2-digit",minute:"2-digit",...(date?{weekday:"short"}:{second:"2-digit"})}):"—"}
 async refresh(){
  if(!this.h||this.busy||this.loading)return;
  this.loading=true;
  try{this.data=await this.h.callApi("GET",path);this.render()}
  catch(e){
   this.updateRoom(null);
   this.view.innerHTML='<div class="info err">Geen actuele gegevens. Controleer de HA-verbinding, de integratie en het RF-log.</div><button data-a="refresh">Opnieuw</button>'
  }finally{this.loading=false}
 }
 render(){
 const s=this.data, entries=Object.entries(s.rooms), calls=entries.filter(([,z])=>z.model.calls),unknown=entries.filter(([,z])=>z.model.calls==null).length;
 const stat=(l,x,b)=>`<div class="box"><small>${l}</small><strong>${x}</strong><small>${b}</small></div>`;
 const series=s.changes.slice().reverse().map(c=>`<div class="event"><span>${this.clock(c.time)}</span><strong>${c.on?"Aan":"Uit"}</strong><span>${esc(c.matches.join(" + ")||"Geen match")}</span></div>`).join("");
 const diagnosisOpen=!!this.view.querySelector("details[open]");
 this.view.innerHTML=`<div class="top"><div class="row"><button class="link" data-a="menu" aria-label="Menu"><svg width="32" height="32" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 13h24v13H4zM8 16v7m5-7v7m6-7v7m5-7v7M8 10c4-3-3-4 1-7m6 7c4-3-3-4 1-7m6 7c4-3-3-4 1-7M7 27v2m18-2v2"/></svg></button><h1>Verwarming</h1></div><button data-a="refresh">Ververs</button></div>
 <div class="overview">${zoneZero(s.rooms["00"]||{})}<div class="status-cards">${stat("Ketelrelais",s.relay==null?"Onbekend":s.relay?"Aan":"Uit","BDR91 · geen vlammeting")}${stat("Vloerverdeler",pct(s.floor),"HCE80 · relaisvraag")}${stat("Centrale vraag",pct(s.controller),"EvoTouch · relaisvraag")}${stat("Relaisstarts",s.relay_starts==null?"—":s.relay_starts,"Afgelopen uur")}</div></div>
 <div class="between space"><small>Laatste RF-melding ${this.clock(s.last_seen)}</small><small>${entries.filter(([,r])=>r.plan.active).length+Object.keys(s.missing).length} lokale programma’s actief</small></div>
 ${s.outage?'<p class="info err">Het RF-log is onbeschikbaar.</p>':""}
 ${s.storage_error?'<p class="info err">Programmaopslag onleesbaar. De app probeert het bij de volgende controle opnieuw.</p>':""}
 ${Object.keys(s.missing).map(k=>`<div class="info err">Zone ${esc(k)} ontbreekt in het log. <button data-a="missing" data-k="${esc(k)}">Pauzeren</button></div>`).join("")}
 ${s.system==="heat"&&(!s.preset||s.preset==="none")?"":'<div class="info err">Nieuwe tijdelijke doelen zijn geblokkeerd. Controleer de centrale stand: '+esc(s.system)+' / '+esc(s.preset)+'</div>'}
 <h2>Kamers</h2><div class="rooms">${entries.map(([key,z])=>{
 const values=Object.values(z.heads).filter(v=>v!=null);
 const core=s.virtual && s.virtual.zones[key];
 const pc=n=>Math.max(0,Math.min(100,(n-5)*4));
 return `<button class="room" data-a="room" data-k="${esc(key)}"><div class="between"><h3>${esc(z.name)}</h3><span>›</span></div>
 <div class="row"><span class="temp">${deg(z.temp)}</span><small>Doel ${deg(z.target)}</small></div>
 ${core?`<div class="small">Virtuele vraag · ${core.call==null?"onbekend":core.call?"ja":"nee"}</div>`:""}
 <div class="track"><i style="width:${pc(z.temp)}%"></i>${z.target==null?"":'<b style="left:'+pc(z.target)+'%"></b>'}</div>
 ${z.sensors?`<div class="small">${esc(z.sensors.primary.source)} · ${age(z.sensors.primary)}</div>`:""}<div class="small">${mode(z)}</div><div class="between"><small>${values.length?"Knopvraag "+pct(Math.max(...values)):isZoneZero(key)?"Interne voeler EvoTouch":"Geen knopmeting"}</small>${z.plan.points?`<span class="badge ${z.plan.active?"":"dim"}">${z.plan.active?"Actief":"Proef"}</span>`:""}</div></button>`}).join("")||"Nog geen zones ontvangen."}</div>
 ${diagnostics(s)}
 ${virtualSummary(s.virtual,t=>this.clock(t))}
 <div class="grid"><section><h2>Proefregeling</h2><div class="box"><h3>${calls.length} van ${entries.length} kamers onder doel</h3><p class="space">${esc(calls.map(([,z])=>z.name).join(", ")||"Geen gemeten warmtetekort ≥ 0,3 °C")}</p><p class="small space">Vergelijkt de temperatuur met het lokale programma of anders het RF-doel. Drempel 0,3 °C. ${unknown} onbekend. Deze berekening schakelt geen relais.</p>
 <div class="thin"></div><div class="between"><span>HCE80-starts</span><b>${s.floor_starts==null?"—":s.floor_starts}</b></div><div class="between"><span>Interval HCE80</span><b>${s.floor_interval==null?"—":fmt(s.floor_interval/60)+" min"}</b></div><div class="between"><span>BDR91 aan-tijd</span><b>${s.relay_duration==null?"—":fmt(s.relay_duration/60)+" min"}</b></div><small>Medianen over het afgelopen uur</small></div></section>
 <section><h2>Relaiswisselingen</h2><div class="box"><p class="small">Bronnen met een passende vraag in de twee seconden vóór de wisseling. Dit is een tijdsverband.</p>${series||'<p class="space">Geen wisselingen in het afgelopen uur.</p>'}</div></section></div>
 <p class="small space">Lokale bediening via RAMSES CC · EvoTouch blijft de fysieke regelaar · 0.9.0</p>`
 if(diagnosisOpen)this.view.querySelector("details").open=true;
 this.updateRoom(s.rooms[this.key]);
 }
 updateRoom(z){
  if(!this.d.open)return;
  const field=id=>this.d.querySelector("#"+id);
  const conflict=z && (z.plan.rev||0)!==this.rev;
  const problem=!z?"Geen actuele zonegegevens. Ververs om opnieuw te controleren.":this.data.storage_error?"Bediening wacht op herstel van de programmaopslag.":conflict?"Het opgeslagen programma is gewijzigd. Sluit en heropen de kamer voor bediening.":"";
  field("reading").innerHTML=z?roomReading(z):"—";
  field("sources").innerHTML=z?sensors(z.sensors):"Geen actuele zonegegevens.";
  field("zoneHeat").innerHTML=z?zoneHeat(this.data.virtual,this.key):"Geen actuele simulatie.";
  field("heads").textContent=z?Object.entries(z.heads).map(([id,v])=>"Knop "+id+" · "+pct(v)).join(" / ")||"Geen individuele knopvraag ontvangen.":"";
  field("zoneMode").textContent=z?mode(z)+(z.mode==null?"":z.mode_at?" · RF "+this.clock(z.mode_at):" · HA-status"):"Modus onbekend";
  const event=z && z.model.event;
  field("planStatus").textContent=event?"Weekdoel "+deg(event.target)+" · volgende wissel "+this.clock(event.next,true)+" → "+deg(event.next_target):"";
  field("planState").textContent=z?(z.plan.active?"Actief":z.plan.points?"Proef":"Geen programma"):"Onbekend";
  field("feedback").innerHTML=z?feedback(z.command,t=>this.clock(t)):"";
  const controls=(z && z.controls) || {};
  field("connection").textContent=problem || [...new Set([controls.boost,controls.reset].filter(Boolean))].join(" ") ||
    (z && z.entity?"Bediening via RAMSES CC.":"Geen gekoppelde RAMSES CC-entiteit.");
  field("lastAction").textContent=(z && z.notice)||"";
  for(const action of ["boost","reset","enable","save","delete","pause"]){
   const button=this.d.querySelector('[data-a="'+action+'"]');
   if(button)button.disabled=!!problem || (["boost","reset","enable"].includes(action) &&
      (!z.entity || !!controls[action]));
  }
 }
 open(k,day=0,draft=null){
 this.key=k;const z=this.data.rooms[k];this.rev=z.plan.rev||0;this.points=draft || (z.plan.points||[]).map(p=>({...p}));this.day=day;
 this.d.scrollTop=0;this.d.innerHTML=`<div class="between dialog-head"><h2>${esc(z.name)}</h2><button data-a="close" aria-label="Sluiten">Sluiten</button></div>
 ${isZoneZero(k)?'<p class="info">Interne voeler van de EvoTouch · zone 00. De gemelde temperatuur wordt rechtstreeks overgenomen.</p>':""}
 <p id="zoneMode" class="small"></p><p class="space" id="reading"></p>
 <div class="row bottom space"><label>Temperatuur<input id="value" type="number" step="0.5" min="5" max="25" value="${z.target==null?"":z.target}"></label>
 <label>Duur<select id="mins"><option value="5">5 min</option><option value="30">30 min</option><option value="60" selected>1 uur</option><option value="120">2 uur</option></select></label>
 <button class="primary" data-a="boost" ${z.entity?"":"disabled"}>Tijdelijk instellen</button></div>
 <button class="space" data-a="reset" ${z.entity?"":"disabled"}>Terug naar Evohome</button>
 <button class="space" data-a="refresh">Ververs status</button>
 <p class="small space" id="connection"></p><p id="feedback" aria-live="polite"></p>
 <p class="small" id="lastAction"></p>
 <div class="thin"></div><div class="between"><h3>Weekprogramma</h3><span id="planState" class="badge"></span></div>
 <p class="small space" id="planStatus"></p>
 <div id="week" class="space"></div>
 <details class="space"><summary>Weekoverzicht van de invoer</summary><div id="preview"></div></details>
 <p class="small space">Opslaan pauzeert de uitvoering. Activeren start pas bij het volgende moment. De tijdelijke instelling duurt tot het volgende moment, maximaal 24 uur. Daarna geldt het Evohome-programma.</p>
 <div class="row space"><button data-a="save">Opslaan als proef</button>
 ${z.plan.active?'<button data-a="pause">Pauzeren</button>':z.plan.points&&z.entity?'<button class="primary" data-a="enable">Activeren</button>':""}</div>
 ${z.plan.points&&!z.plan.active?'<button class="link space" data-a="delete">Proefprogramma wissen</button>':""}
 <p id="notice" role="status"></p>
 <details class="space"><summary>Bronnen en virtuele warmtevraag</summary>
 <p id="heads" class="small"></p><section id="zoneHeat" class="space"></section><section id="sources" class="space"></section></details>`;
 this.d.querySelector("#week").oninput=()=>{this.read();this.preview()};
 this.draw();if(!this.d.open)this.d.showModal();this.updateRoom(z);this.d.scrollTop=0
 }
 draw(){
 const day=this.day;
 const count=this.points.filter(p=>p.day===day).length;
 this.d.querySelector("#week").innerHTML=`<div class="row">${days.map((n,i)=>`<button class="day ${day===i?"primary":""}" aria-pressed="${day===i}" data-a="day" data-i="${i}">${n}</button>`).join("")}</div>
 <p class="small space">${days[day]} · ${count} momenten · ${this.points.length}/56 deze week</p>
 ${this.points.map((p,i)=>p.day===day?`<div class="slot" data-index="${i}"><input type="time" aria-label="Tijd" value="${esc(p.time)}"><input type="number" min="5" max="25" step=".5" aria-label="Doeltemperatuur" value="${esc(p.target)}"><button data-a="del" data-i="${i}" aria-label="Verwijder">×</button></div>`:"").join("")}
 <div class="row space"><button data-a="add" ${this.points.length>=56?"disabled":""}>+ Moment</button><button data-a="copy">Kopieer naar werkdagen</button><button data-a="all">Alle dagen</button></div>`
 this.preview()
 }
 preview(){
  const rows=days.map((label,day)=>{
   const points=this.points.filter(p=>p.day===day).sort((a,b)=>a.time.localeCompare(b.time));
   const text=points.map(p=>(p.time||"Tijd ontbreekt")+" · "+deg(p.target)).join(" / ");
   const empty=this.points.length?"Vorig weekdoel loopt door":"Geen momenten";
   return "<p><b>"+label+"</b> · "+esc(text||empty)+"</p>"
  });
  this.d.querySelector("#preview").innerHTML=rows.join("")
 }
 read(){this.d.querySelectorAll(".slot").forEach(row=>{const [t,n]=row.querySelectorAll("input");const p=this.points[Number(row.dataset.index)];p.time=t.value;p.target=Number(n.value)})}
 async click(e){
 const b=e.target.closest("button");if(!b||this.busy)return;const a=b.dataset.a,i=Number(b.dataset.i);
 if(a==="menu"){this.dispatchEvent(new CustomEvent("hass-toggle-menu",{bubbles:true,composed:true}));return}
 if(a==="refresh")return this.refresh();
 if(a==="room")return this.open(b.dataset.k);
 if(a==="close")return this.d.close();
 if(a==="missing"){this.key=b.dataset.k;this.rev=this.data.missing[this.key];return this.post("pause",{})}
 this.read();
 if(a==="day"){this.day=i;return this.draw()}
 if(a==="del"){this.points.splice(i,1);return this.draw()}
 if(a==="add"){const n=this.points.filter(p=>p.day===this.day).length;this.points.push({day:this.day,time:["07:00","22:00"][n]||"",target:n?15:19});return this.draw()}
 if(a==="all"||a==="copy"){
  const source=this.points.filter(p=>p.day===this.day);if(!source.length||!confirm("Bestaande momenten op de gekozen dagen vervangen door die van "+days[this.day]+"?"))return;
  const count=a==="all"?7:5;const keep=this.points.filter(p=>p.day>=count);if(keep.length+count*source.length>56)return this.notice("Kopiëren zou meer dan 56 momenten opleveren.",true);this.points=keep;for(let j=0;j<count;j++)this.points.push(...source.map(p=>({...p,day:j})));return this.draw()
 }
 const z=this.data.rooms[this.key];
 if(a==="save")return this.post(a,{points:this.points});
 if(a==="pause")return this.post(a,{});
 if(a==="enable"&&JSON.stringify(this.points)!==JSON.stringify(z.plan.points)){this.notice("Sla de aangepaste momenten eerst op.",true);return}
 const target=Number(this.d.querySelector("#value").value),minutes=Number(this.d.querySelector("#mins").value);
 if(a==="boost"&&(!target||target<5||target>25||target*2%1)){this.notice("Kies 5 tot 25 °C in stappen van 0,5.",true);return}
 const q={delete:"Dit lokale proefprogramma wissen?",boost:"Tijdelijk "+deg(target)+" voor "+minutes+" minuten aanvragen?",reset:"Lokaal programma pauzeren en het Evohome-programma hervatten?",enable:"Op ieder gepland moment een tijdelijke instelling naar EvoTouch sturen? Bij een handmatige instelling of ontbrekende actuele gegevens kan een moment worden overgeslagen."};
 if(q[a]&&confirm(z.name+" · "+q[a]))await this.post(a,{target,minutes,confirm:true})
 }
 notice(s,error=false){const n=this.d.querySelector("#notice");if(n){n.textContent=s;n.className="info"+(error?" err":"");n.scrollIntoView({block:"nearest"})}}
 async post(op,extra){
 if(this.busy)return;if(this.loading){this.notice("Even wachten tot verversen klaar is.",true);return}
 this.busy=true;const key=this.key;
 try{
  this.data=await this.h.callApi("POST",path,{op,key,rev:this.rev,...extra});
  this.render();
  if(this.d.open && this.data.rooms[key]){
   const draft=["boost","reset","pause"].includes(op)?this.points:null;
   this.open(key,this.day,draft)
  }
 }catch(e){
  const message=(e.body&&e.body.message)||e.message||e.error||"Opdracht mislukt.";
  if(this.d.open){this.updateRoom(null);this.notice(message+" Ververs de status.",true)}else alert(message)
 }finally{this.busy=false}
 }
}
if(!customElements.get("evohome-local-panel"))customElements.define("evohome-local-panel",EvoLocal);
