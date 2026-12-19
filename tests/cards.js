// Offline DOM regression tests. Run with node tests/cards.js and jsdom installed.
const assert=require("assert");
const {JSDOM}=require("jsdom");
const fs=require("fs");
const path=require("path");
const script=name=>fs.readFileSync(path.join(__dirname,"../custom_components/evohome_controller",name+".js"),"utf8");
const tick=()=>new Promise(resolve=>setImmediate(resolve));

async function test(language, nl){
 const {window}=new JSDOM("");
 window.HTMLElement.prototype.scrollIntoView=()=>{};
 // The distro jsdom rejects ES classes in customElements.define.
 const registry=new Map();
 const customElements={get:key=>registry.get(key),define(key,ctor){
  assert(!registry.has(key));registry.set(key,ctor);
 }};
 class Host{
  constructor(){this.host=window.document.createElement("div");this.style=this.host.style}
  attachShadow(options){return this.shadowRoot=this.host.attachShadow(options)}
 }
 for(const file of nl?["extras","week","week","panel","panel"]:["week","extras","panel"])Function("HTMLElement","customElements","window","location",script(file))(Host,customElements,window,window.location);
 const name="Room <img> & Dag";
 const points=Array.from({length:7},(_,day)=>({day,time:"00:00",target:19.5}));
 const sample={source:"EvoTouch intern",status:"fresh",age_s:1,value:20};
 const room={name,model:{calls:true},plan:{points},temp:20,target:19.5,mode:0,heads:{},
  controls:{boost:"Geen verwarmingszone."},notice:"12:00 · Tijdelijke instelling verstuurd",
  sensors:{primary:sample,target:sample,rf:[],ha:[],shadow:{}}};
 const hass={language,user:{is_admin:true},states:{
  "sensor.demo":{entity_id:"sensor.demo",state:"20",attributes:{device_class:"temperature",unit_of_measurement:"°C"}}},
  async callWS({type,changes}){
   if(changes)throw {message:"Ongeldige tijd."};
   if(type.endsWith("/week"))return {plans:{"00":{name,points}},revision:"demo"};
   if(type.endsWith("/sensor"))return {zone:name,sensor:"sensor.demo"};
   assert(type.endsWith("/equipment"));
   return {names:{"00":name},heads:{},hints:{},slots:{phase:"Ketelstatus"},settings:{windows:{},meters:{phase:"sensor.demo"}}};
  },
  async callApi(method){
   if(method==="POST")throw {body:{message:"Ongeldige duur."}};
   return {rooms:{"00":room},changes:[],missing:{},system:"heat",timezone:"UTC",last_seen:1,
    virtual:{zones:{"00":{call:true}},reason:"running",starts:1}};
  }};
 async function mount(tag){
  const el=new (registry.get(tag))();
  if(el.setConfig)el.setConfig({});
  el.hass=hass;
  if(el.refresh)await el.refresh();
  await tick();
  assert(!el.shadowRoot.querySelector("img"));
  return el;
 }
 const week=await mount("evohome-controller-week");
 assert.equal(week.root.querySelector(".long").textContent,nl?"Maandag":"Monday");
 assert.equal(week.root.querySelector("#room").value,"00");
 assert(week.root.querySelector("#readout").textContent.includes(nl?"19,5":"19.5"));
 week.copyMenu(false);
 await week.sensorBox();
 assert(week.root.querySelector("#sensor").textContent.includes(nl?"Actieve sensor":"Active sensor"));
 week.plan[0].target=20;
 await week.save();
 assert.equal(week.root.querySelector("#msg").textContent,nl?"Ongeldige tijd.":"Invalid time.");
 const input=week.root.querySelector("#val");
 input.value="18.5";
 input.oninput();
 week.hass={...hass,language:nl?"en":"nl"};
 assert.equal(week.root.querySelector("#val").value,"18.5");
 assert.equal(week.plan[0].target,20);
 assert.equal(week.root.querySelector("#save").textContent,nl?"Save":"Opslaan");
 for(const tag of ["settings","extras"]){
  const el=await mount("evohome-controller-"+tag);
  assert(el.r.textContent.includes(nl?"Ketelstatus":"Boiler status"));
 }
 const panel=await mount("evohome-local-panel");
 panel.d.showModal=()=>{panel.d.open=true};
 assert.equal(panel.view.querySelector("h1").textContent,nl?"Verwarming":"Heating");
 panel.open("00");
 assert(panel.d.textContent.includes(nl?"Weekprogramma":"Weekly schedule"));
 assert(panel.d.textContent.includes(nl?"Geen verwarmingszone.":"Not a heating zone."));
 assert(panel.d.textContent.includes(nl?"Tijdelijke instelling verstuurd":"Temporary setting sent"));
 await panel.post("save",{});
 assert(panel.d.textContent.includes(nl?"Ongeldige duur.":"Invalid duration."));
 panel.d.querySelector("#value").value="17.5";
 panel.hass={...hass,language:nl?"en":"nl"};
 assert.equal(panel.d.querySelector("#value").value,"17.5");
 assert.equal(panel.view.querySelector("h1").textContent,nl?"Heating":"Verwarming");
 window.close();
}
(async()=>{for(const lang of ["en","nl","nl-BE","de",undefined])await test(lang,!!lang&&lang.startsWith("nl"));console.log("Card tests passed");})().catch(err=>{console.error(err);process.exit(1)});
