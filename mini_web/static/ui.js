import {makeScene} from "/scene.js";

const $ = id => document.getElementById(id);
const codes = ["de","en","pl"];
const locales = {de:"de-DE",en:"en-GB",pl:"pl-PL"};
const modules = ["system","wlan","sdr","usb","bluetooth","alerts"];
const valid = n => typeof n === "number" && Number.isFinite(n);
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const read = (store, key) => {
  try { return store.getItem("mini05."+key); } catch { return null; }
};
const save = (store, key, value) => {
  try { store.setItem("mini05."+key,value); } catch { /* Optional browser storage. */ }
};
const prefs = {
  animations: read(localStorage,"animations") === null ? !reduced.matches : read(localStorage,"animations")==="true",
  motion: Math.min(3,Math.max(.25,Number(read(localStorage,"motion"))||1)),
  energy: read(localStorage,"energy")==="true",
};
let language="de", catalog, state, remote=false, token, selected=0, pending=false, message="";
let drawScene, sceneKind, sceneOpened, ready=false, count=0, stage="web_boot", lastClock=-1;
let timer, polling=false, angle=0, lastPose=0, frameHandle, wifiOptions="";

function element(tag,value,attrs={}) {
  const node=document.createElement(tag);
  if (value !== undefined) node.textContent=value;
  for (const [name,text] of Object.entries(attrs)) node.setAttribute(name,text);
  return node;
}

function tr(key) {
  const value=catalog[key]?.[language];
  if (typeof value !== "string" || !value) throw new Error("Missing UI translation: "+key);
  return value;
}

const value = x => x == null ? tr("unknown") : typeof x === "boolean" ? tr(x?"on":"off") : String(x);
const status = x => typeof x === "string" && catalog[x.toLowerCase()] ? tr(x.toLowerCase()) : value(x);
const number = n => new Intl.NumberFormat(locales[language],{maximumFractionDigits:1}).format(n);
const unit = (n,u) => valid(n) ? number(n)+" "+u : tr("unknown");
const time = stamp => stamp && !isNaN(Date.parse(stamp))
  ? new Intl.DateTimeFormat(locales[language],{timeStyle:"medium",hour12:false}).format(new Date(stamp)) : tr("unknown");
const speed = n => unit(valid(n)?n/1000:null,"Mbit/s");
const summary = (...fields) => fields.join("  ·  ");
const pair = (key,n) => tr(key)+": "+n;
const unavailable = () => [[tr("unknown")]];

function retranslate() {
  document.documentElement.lang=language;
  document.querySelectorAll("[data-text]").forEach(node=>{node.textContent=tr(node.dataset.text);});
  $("flags").setAttribute("aria-label",tr("language_help"));
  $("metrics").setAttribute("aria-label",tr("telemetry"));
  $("navigation").setAttribute("aria-label",tr("web_module"));
  $("settings").setAttribute("aria-label",tr("settings"));
  $("scene").setAttribute("aria-label",tr(sceneKind==="saver"?"screensaver":"web_boot"));
  $("wifi-adapter").setAttribute("aria-label",tr("adapter"));
  for (const button of document.querySelectorAll("[data-language]")) {
    const name=tr(button.dataset.language);
    button.title=name;
    button.setAttribute("aria-label",name);
    button.setAttribute("aria-pressed",button.dataset.language===language);
  }
  for (const [i,button] of [...$("navigation").children].entries())
    button.textContent="M"+(i+1)+"  "+tr(modules[i]).toUpperCase();
  lastClock=-1;
  updateProgress();
  refresh();
}

function table(headings, rows, title, empty="no_devices") {
  const block=element("section",undefined,{class:"panel"});
  if (title) block.append(element("h3",tr(title)));
  const frame=element("div",undefined,{class:"table-frame",tabindex:"0"});
  const grid=element("table"), head=grid.createTHead().insertRow(), body=grid.createTBody();
  for (const key of headings) head.append(element("th",tr(key),{scope:"col"}));
  if (!rows.length) {
    body.insertRow().append(element("td",tr(empty),{colspan:headings.length}));
  } else {
    for (const row of rows) {
      const line=body.insertRow();
      for (const cell of row) line.insertCell().textContent=cell;
    }
  }
  frame.append(grid);block.append(frame);return block;
}

function duration(n) {
  if (!valid(n)) return tr("unknown");
  const min=Math.floor(n/60), pad=v=>String(v).padStart(2,"0");
  return Math.floor(min/1440)+" "+tr("days_short")+" "+pad(Math.floor(min%1440/60))+":"+pad(min%60)+" h";
}

const linkRoles = route => status(route?.role)+" / "+value(route?.metric);
const fieldTitles={mode:"mode",channel:"channel",frequency_mhz:"web_mhz",metric_ipv4:"route4",metric_ipv6:"route6",role_ipv4:"route4",role_ipv6:"route6"};

function system(data, snapshot) {
  const disk=data.disk||{};
  const storage=valid(disk.used_bytes)&&valid(disk.total_bytes)
    ? number(disk.used_bytes/2**30)+" / "+number(disk.total_bytes/2**30)+" GiB · "+unit(disk.used_pct,"%")
    : tr("unknown");
  const rows=[["host",value(data.host)],["cpu",unit(data.cpu_pct,"%")],["ram",unit(data.ram_pct,"%")],
    ["temperature",unit(data.cpu_temperature_c,"°C")],["uptime",duration(data.uptime_s)],["disk",storage]];
  return [pair("web_last",time(snapshot.sample_at)),table(["system","web_value"],rows.map(([k,v])=>[tr(k),v]))];
}

function wlan(data) {
  const adapters=data.adapters;
  const rows=(adapters||[]).map(item=>[
    value(item.name),status(item.attachment),value(item.model),value(item.driver),value(item.usb_id),status(item.mode),
    value(item.channel),unit(item.frequency_mhz,"MHz"),linkRoles(item.routing?.ipv4),linkRoles(item.routing?.ipv6),
    unit(item.rx_bps,"B/s"),unit(item.tx_bps,"B/s"),status(item.comparison)+
      (item.differences?.length ? " · "+item.differences.map(diff=>
        (fieldTitles[diff.field]?tr(fieldTitles[diff.field]):diff.field)+": "+value(diff.expected)+" → "+value(diff.observed)).join(", ") : "")
  ]);
  const names=(adapters||[]).map(item=>item.name), identity=JSON.stringify(names);
  const chooser=$("wifi-adapter");
  if (identity!==wifiOptions) {
    const keep=chooser.value;
    chooser.replaceChildren(...names.map(name=>element("option",name,{value:name})));
    if (names.includes(keep)) chooser.value=keep;
    wifiOptions=identity;
  }
  chooser.disabled=!names.length;
  const inventory=table(["adapter","status","model","driver","usb_id","mode","channel","frequency","route4","route6","rx","tx","compare"],
                        adapters ? rows : unavailable(),undefined,"no_wireless");
  inventory.classList.add("wifi-table");
  return [summary(pair("preferred4",value(data.preferred?.ipv4?.interface)),pair("preferred6",value(data.preferred?.ipv6?.interface))),
    inventory];
}

function sdr(data) {
  const rows=data.devices?.map(item=>[value(item.port),value(item.id),value(item.model),status(item.status)]);
  return [summary(...["status","stream","rx","tx"].map(key=>pair(key,status(data[key])))),
    table(["port","usb_id","model","status"],rows??unavailable())];
}

function usb(data,snapshot) {
  const rows=data?.map(item=>{
    const [vid,pid]=(item.id||"").split(":");
    return [value(item.port),value(vid||null),value(pid||null),value(item.name),
      value(item.drivers?.join(", ")||null),speed(item.speed_kbps),value(item.hub),status(item.status)];
  });
  return [pair("usb_state",status(snapshot.usb_state)),table(["port","web_vid","web_pid","device","driver","speed","hub","status"],rows??unavailable())];
}

function bluetooth(data) {
  const adapters=data.adapters?.map(item=>[value(item.name),value(item.usb_id),value(item.powered),value(item.connected),value(item.active)]);
  const nordic=data.nordic?.map(item=>[value(item.name),value(item.id),status(item.mode),value(null),value(null)])||[];
  return [pair("activity",value(data.active)),
    table(["adapter","usb_id","power","connected","activity"],adapters ? [...adapters,...nordic] : nordic.length?nordic:unavailable()),
    table(["adapter","device"],data.connections?.map(item=>[value(item.adapter),value(item.name)])??unavailable(),"connections","no_connections")];
}

function alertText(code) {
  if (code==="dongle_lost") return "usb_lost";
  if (/^(usb_interrupted|telemetry_send)/.test(code)) return "serial_error";
  if (code.startsWith("wlan.mismatch")) return "mismatch";
  if (code.endsWith("stale")) return "stale_error";
  return ["sender_busy","engine_failure"].includes(code)?code:"source_error";
}

function alerts(snapshot) {
  const events={transport:"transport_event",alert_raised:"raised",alert_cleared:"cleared"};
  const active=snapshot.alerts?.map(item=>[status(item.priority),item.code,tr(alertText(item.code))]);
  const changes=snapshot.events?.slice().reverse().map(item=>[time(item.at),
    status(events[item.kind]||item.kind),item.kind==="transport"?status(item.state):value(item.alert?.code||item.code||item.port||item.tty)]);
  return [pair("telemetry",status(remote?snapshot.transport?.freshness:null)),
    table(["status","code","alerts"],active??unavailable(),"active_alerts","no_alerts"),
    table(["time","events","code"],changes??unavailable(),"events","no_events")];
}

function renderChart() {
  if (selected>1 || document.hidden) return;
  const plot=$("chart"), box=plot.getBoundingClientRect();
  if (box.width<100) return;
  const dpr=Math.min(devicePixelRatio,1.5);
  const w=Math.round(box.width), h=Math.round(box.height);
  plot.width=w*dpr;plot.height=h*dpr;
  const ctx=plot.getContext("2d");ctx.scale(dpr,dpr);
  const series=selected===0 ? state?.history?.map(item=>[item.cpu_pct,item.ram_pct]) : state?.wifi_history?.[$("wifi-adapter").value];
  const max=selected===0?100:Math.max(1,...(series||[]).flat().filter(valid));
  const left=64,right=w-17,bottom=h-34,top=17;
  ctx.font="11px 'Gold Mono', monospace";
  for (let i=0;i<5;i++) {
    const y=bottom-i*(bottom-top)/4;
    ctx.strokeStyle="#27444f";ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(right,y);ctx.stroke();
    ctx.textAlign="right";ctx.fillStyle="#a3b8c5";ctx.fillText(number(i*max/4),left-6,y+3);
  }
  if (!series?.some(row=>row.some(valid))) {
    ctx.textAlign="center";ctx.fillText(tr("telemetry_history_empty"),(left+right)/2,(top+bottom)/2);
  }
  for (let channel=0;channel<2;channel++) {
    ctx.strokeStyle=channel===0?"#b6ff00":selected===0?"#00d9ff":"#ff63be";
    ctx.fillStyle=ctx.strokeStyle;ctx.lineWidth=2;ctx.beginPath();
    let drawing=false;
    for (const [i,row] of (series||[]).entries()) {
      if (!valid(row[channel])) {drawing=false;continue;}
      const x=left+(right-left)*(60-series.length+i)/59;
      const y=bottom-(bottom-top)*Math.min(row[channel]/max,1);
      if (drawing) ctx.lineTo(x,y); else {ctx.moveTo(x,y);ctx.fillRect(x-1,y-1,2,2);}
      drawing=true;
    }
    ctx.stroke();ctx.textAlign="left";
    ctx.fillText(tr((selected===0?["cpu","ram"]:["rx","tx"])[channel]),left+channel*80,h-11);
  }
}

function renderModule() {
  const shot=state?.snapshot||{}, sample=shot.sample||{};
  const results=[
    ()=>system(sample.system||{},shot),()=>wlan(sample.wlan||{}),()=>sdr(sample.sdr||{}),
    ()=>usb(sample.usb,shot),()=>bluetooth(sample.bt||{}),()=>alerts(shot)
  ];
  const [detail,...tables]=results[selected]();
  $("module-title").textContent="M"+(selected+1)+"  "+tr(modules[selected]).toUpperCase();
  $("module-summary").textContent=detail;
  const old=[...$("tables").querySelectorAll(".table-frame")].map(node=>[node.scrollLeft,node.scrollTop]);
  $("tables").replaceChildren(...tables);
  tables.forEach((node,i)=>{
    if (old[i]) [node.querySelector(".table-frame").scrollLeft,node.querySelector(".table-frame").scrollTop]=old[i];
  });
  $("trends").hidden=selected>1;
  $("wifi-adapter").hidden=selected!==1;
  const chartTitle=tr(selected===0?"sys_chart":"traffic_chart");
  $("chart-title").textContent=chartTitle;
  $("chart").setAttribute("aria-label",chartTitle);
  renderChart();
}

function refresh() {
  if (!catalog) return;
  const shot=state?.snapshot||{}, usb=shot.dongle||{}, system=shot.sample?.system||{}, transport=shot.transport||{};
  const phase=shot.engine_state;
  $("link").textContent=status(remote?shot.usb_state:null);
  $("link").dataset.state=remote?shot.usb_state:"error";
  $("port").textContent=summary(value(usb.tty),speed(usb.speed_kbps));
  $("device-approval").textContent=remote&&shot.device_approval?tr(shot.device_approval):"";
  $("start").disabled=!remote||pending||!["error","stopped"].includes(phase);
  $("stop").disabled=!remote||pending||!["starting","running"].includes(phase);
  $("notice").hidden=!message;
  $("notice").textContent=message?tr(message):"";
  const fresh=remote?transport.freshness:null;
  const readings=[
    ["cpu",unit(system.cpu_pct,"%")],["ram",unit(system.ram_pct,"%")],["temperature",unit(system.cpu_temperature_c,"°C")],
    ["telemetry",status(fresh),fresh==="STALE"?"warning":fresh==="OFFLINE"||!remote?"error":""],
    ["alerts",value(shot.alerts?.length),shot.alerts?.length?"error":""]
  ];
  $("metrics").replaceChildren(...readings.map(([key,result,tone])=>{
    const node=element("div",undefined,{class:"metric"});
    node.append(element("span",tr(key)),element("strong",result,{"data-tone":tone||""}));
    return node;
  }));
  $("transport").textContent=summary(pair("host",status(remote?shot.host_status:null)),
    pair("frames",value(transport.frames_written)),pair("ack",value(transport.dongle_processing_confirmed)));
  renderModule();
}

async function request(path,options={}) {
  const response=await fetch(path,{cache:"no-store",signal:AbortSignal.timeout(2500),...options});
  const result=await response.json();
  if (!response.ok) throw new Error(result.error||"web_unavailable");
  return result;
}

function notice(error) {
  message=catalog?.[error.message]?error.message:"web_unavailable";
}

async function poll() {
  if (polling) return;
  polling=true;clearTimeout(timer);
  const started=performance.now();
  try {
    state=await request("/api/state"); remote=true;
    if (message==="web_unavailable") message="";
  } catch (error) {
    remote=false;notice(error);
  } finally {
    polling=false;refresh();
    timer=setTimeout(poll,Math.max(100,(document.hidden?4000:1000)-(performance.now()-started)));
  }
}

async function command(action) {
  if (pending) return;
  pending=true;message="";refresh();
  try {
    await request("/api/host",{method:"POST",headers:{"Content-Type":"application/json","X-Mini-CSRF":token},
      body:JSON.stringify({action})});
  } catch (error) {
    notice(error);
    if (error.message==="web_csrf") {
      try {token=(await request("/api/session")).token;} catch { /* Wait for the desktop app. */ }
    }
  } finally {
    pending=false;await poll();refresh();
  }
}

function updateProgress() {
  if (!catalog) return;
  $("progress").value=count;
  $("progress-label").textContent=tr(stage)+" · "+Math.round(count*100/4)+"%";
  $("skip").disabled=!ready;
}

function openScene(kind) {
  sceneKind=kind;sceneOpened=performance.now();lastClock=-1;
  $("boot").hidden=kind!=="intro";$("saver").hidden=kind!=="saver";
  $("scene").setAttribute("aria-label",tr(kind==="saver"?"screensaver":"web_boot"));
  if (!$("scene").open) $("scene").showModal();
  drawScene?.(0,false);
  wake();
}

function updateClock(now) {
  const second=Math.floor(now.getTime()/1000);
  if (second===lastClock) return;
  lastClock=second;
  $("clock").textContent=new Intl.DateTimeFormat(locales[language],{timeStyle:"medium",hourCycle:"h23"}).format(now);
  $("calendar").textContent=new Intl.DateTimeFormat(locales[language],{dateStyle:"full"}).format(now);
}

function animate(now) {
  frameHandle=null;
  const open=$("scene").open;
  if (open && sceneKind==="intro" && ready && now-sceneOpened>=10000) $("scene").close();
  if (open && sceneKind==="saver") updateClock(new Date());
  if (prefs.animations && now-lastPose>=1000/(prefs.energy?15:30)-2) {
    const rate=["rx","tx","rx_tx"].includes(state?.snapshot?.animation) ? 1.5 :
      ["waiting","stale","error"].includes(state?.snapshot?.animation) ? .45 : 1;
    angle=(angle+360*Math.min(now-lastPose,100)*prefs.motion*rate/4000)%360;
    if (!open) $("brand-mark").style.transform="perspective(280px) rotateY("+angle+"deg)";
    if (open && drawScene) drawScene((now-sceneOpened)/1000*prefs.motion,true);
    lastPose=now;
  }
  wake();
}

function wake() {
  if (frameHandle==null && !document.hidden && (prefs.animations||$("scene").open)) frameHandle=requestAnimationFrame(animate);
}

function bind() {
  for (const [i,key] of modules.entries()) {
    const button=element("button",undefined,{type:"button","data-module":key,"aria-current":i===0});
    button.addEventListener("click",()=>{
      selected=i;
      for (const [j,item] of [...$("navigation").children].entries()) item.setAttribute("aria-current",i===j);
      $("tables").replaceChildren();renderModule();
    });
    $("navigation").append(button);
  }
  for (const button of document.querySelectorAll("[data-language]")) button.addEventListener("click",()=>{
    language=button.dataset.language;save(localStorage,"language",language);retranslate();
  });
  window.addEventListener("storage",event=>{
    if (event.key==="mini05.language" && codes.includes(event.newValue)) {language=event.newValue;retranslate();}
  });
  $("start").addEventListener("click",()=>command("start"));
  $("stop").addEventListener("click",()=>command("stop"));
  $("wifi-adapter").addEventListener("change",renderChart);
  new ResizeObserver(renderChart).observe($("trends"));
  $("settings-button").addEventListener("click",()=>$("settings").showModal());
  $("settings-close").addEventListener("click",()=>$("settings").close());
  $("saver-button").addEventListener("click",()=>openScene("saver"));
  $("skip").addEventListener("click",()=>$("scene").close());
  $("saver-close").addEventListener("click",()=>$("scene").close());
  $("scene").addEventListener("click",event=>{if(sceneKind==="saver" && event.target!==$("saver-close")) $("scene").close();});
  $("scene").addEventListener("close",()=>{if(sceneKind==="intro"&&ready) save(sessionStorage,"intro","true");});
  for (const key of ["animations","motion","energy"]) {
    const node=$(key), field=key==="motion"?"value":"checked";
    node[field]=prefs[key];
    node.addEventListener("input",()=>{
      prefs[key]=key==="motion"?Number(node[field]):node[field]; save(localStorage,key,prefs[key]);
      if (!prefs.animations) {$("brand-mark").style.transform="";drawScene?.(0,false);}
      wake();
    });
  }
  document.addEventListener("visibilitychange",()=>{
    if (document.hidden && frameHandle!=null) {cancelAnimationFrame(frameHandle);frameHandle=null;}
    if (!document.hidden) {poll();wake();}
  });
}

async function start() {
  catalog=await request("/translations.json");
  for (const [key,translations] of Object.entries(catalog)) {
    if (!codes.every(code=>typeof translations[code]==="string"&&translations[code].trim()))
      throw new Error("Invalid translation: "+key);
  }
  language=read(localStorage,"language");
  if (!codes.includes(language)) language="de";
  bind(); retranslate();
  $("local-url").textContent=location.origin;
  count=1;updateProgress();
  if (!read(sessionStorage,"intro") && !reduced.matches) openScene("intro");
  const art=makeScene($("art")).then(draw=>{drawScene=draw;draw(0,false);count++;stage="assets_ready";updateProgress();});
  const boot=(async()=>{
    const session=await request("/api/session");token=session.token;
    if (!codes.includes(read(localStorage,"language")) && codes.includes(session.language)) {
      language=session.language;retranslate();
    }
    count++;stage="engine_ready";updateProgress();
    state=await request("/api/state");remote=true;
    count++;stage="web_data_ready";updateProgress();refresh();
  })();
  const results=await Promise.allSettled([art,boot]);
  ready=results.every(item=>item.status==="fulfilled");
  if (!ready) {
    const failure=results.find(item=>item.status==="rejected").reason;
    notice(failure);updateProgress();$("scene").close();
  }
  updateProgress();refresh();wake();timer=setTimeout(poll,1000);
}

start().catch(error=>{
  console.error(error);
  $("notice").hidden=false;
  $("notice").textContent="MIXU CYBERLINK MINI · "+error.message;
});
