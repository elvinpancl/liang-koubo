(() => {
"use strict";
const $ = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const root = JSON.parse($("review-data").textContent);
const v = $("movie"), preview = $("preview"), art = $("art"), surface = $("surface"), track = $("track");
const storageKey = "koubo-review:" + root.id;
const svgNS = "http://www.w3.org/2000/svg";
const icons = {
  hash:"M4 9h16M4 15h16M10 4 7 20M17 4l-3 16",
  help:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M9.4 9a2.65 2.65 0 0 1 5.2.65c0 2.2-2.6 2.1-2.6 4M12 17h.01",
  import:"M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 15V3M7.5 7.5 12 3l4.5 4.5",
  download:"M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 3v12m-4.5-4.5L12 15l4.5-4.5",
  chevron:"m9 6 6 6-6 6",left:"m15 6-6 6 6 6",right:"m9 6 6 6-6 6",down:"m6 9 6 6 6-6",
  expand:"M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5",collapse:"M9 4v5H4m16 0h-5V4M4 15h5v5m6 0v-5h5",
  pointer:"M4 3.5 20.5 11l-7.1 2.4L11 20.5z",ellipse:"M22 12a10 8 0 1 1-20 0 10 8 0 0 1 20 0Z",
  rect:"M3 5h18v14H3z",arrow:"M4 20 20 4M8 4h12v12",
  pen:"m4 16 12-12c2.5-2.5 6.5 1.5 4 4L8 20l-5 1 1-5Zm10-10 4 4M4 16l4 4",
  undo:"M3 10h11a6 6 0 0 1 0 12h-4M3 10l6-6M3 10l6 6",
  eye:"M2 12q10-15 20 0-10 15-20 0m13 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  hidden:"M3 3l18 18M8 5.5C14 3 19 8 22 12a20 20 0 0 1-3 4M5 8l-3 4c4 6 9 9 15 5M10 10a3 3 0 0 0 4 4",
  minus:"M5 12h14",plus:"M5 12h14M12 5v14",
  back:"M5 5v14M19 5 9 12l10 7V5Z",forward:"M19 5v14M5 5l10 7-10 7V5Z",
  play:"M7 4.5v15L19 12Z",pause:"M6.5 5h3v14h-3zM14.5 5h3v14h-3z",
  loop:"M3 12V9a3 3 0 0 1 3-3h13l-3-3m3 3-3 3m5 3v3a3 3 0 0 1-3 3H5l3 3m-3-3 3-3",
  sound:"M3 9v6h4l5 4V5L7 9H3Zm13 0q3 3 0 6m3-9q6 6 0 12",
  muted:"M3 9v6h4l5 4V5L7 9H3ZM16 9l6 6m0-6-6 6",
  comments:"M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 4V6a2 2 0 0 1 2-2ZM7.5 9h9M7.5 13H14",
  list:"M8 5h13M8 12h13M8 19h13M3 5h.3M3 12h.3M3 19h.3",search:"M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5",
  close:"M6 6l12 12M18 6 6 18",pin:"M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Zm-5.5 0a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0",
  in:"M11 4H6v16h5m1-8h9m-9 0 4-4m-4 4 4 4",out:"M13 4h5v16h-5m-1-8H3m9 0-4-4m4 4-4 4",
  sort:"M4 7h11M4 12h8M4 17h5M18 5v14m-4-4 4 4 4-4",
  lock:"M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 15v2",
  done:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M8 12l3 3 5-6",
  bin:"M4 6h16m-14 0 1 15h10l1-15M9 6V3h6v3m-5 4v7m4-7v7",
  edit:"M12 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-7M9 15l1-4 9-9 3 3-9 9-4 1Z"
};
function svg(tag, attrs) {
  const node=document.createElementNS(svgNS,tag);
  for (const [k,value] of Object.entries(attrs)) node.setAttribute(k,value);
  return node;
}
function icon(name) {
  const s=svg("svg",{viewBox:"0 0 24 24",stroke:"currentColor","stroke-width":1.75,
    "stroke-linejoin":"round","stroke-linecap":"round",fill:["play","pause"].includes(name)?"currentColor":"none","aria-hidden":"true"});
  s.append(svg("path",{d:icons[name]}));
  return s;
}
for (const el of all("[data-icon]")) {
  el.prepend(icon(el.dataset.icon));
  if (el.title && !el.textContent.trim()) el.setAttribute("aria-label",el.title);
}
function el(tag,cls,text) {
  const e=document.createElement(tag); e.className=cls || "";
  if(text!==undefined) e.textContent=text;
  return e;
}
function button(title,graphic,fn,cls="icon",text="") {
  const b=el("button",cls,text); b.title=title; b.setAttribute("aria-label",title);
  if(graphic) b.prepend(icon(graphic));
  b.onclick=e=>{e.stopPropagation();fn();};
  return b;
}
function toast(msg) {
  clearTimeout(toast.timer); $("toast").textContent=msg; $("toast").hidden=false;
  toast.timer=setTimeout(()=>$("toast").hidden=true,3000);
}
function ask(title, msg, yes, callback) {
  v.pause(); $("question").textContent=title; $("detail").textContent=msg; $("accept").textContent=yes;
  $("accept").onclick=()=>{$("confirm").close();callback();};
  $("confirm").showModal();
}
function label(id, graphic, text) { $(id).replaceChildren(icon(graphic),document.createTextNode(text)); }
const pad=(n,len=2)=>String(n).padStart(len,"0"), clamp=(x,min,max)=>Math.max(min,Math.min(max,x));
// Non-drop timecode: 59.94 counts 00…59. Decode and annotate with the real PTS.
function rate(c){
  const [num,den=1]=c.fps.split("/").map(Number);
  return Math.max(1,Math.round(num/den));
}
function firstAt(pts,us){
  let a=0,b=pts.length;
  while(a<b){const m=(a+b)>>1;if(pts[m]<us)a=m+1;else b=m;}
  return a;
}
const formatCode=(s,f)=>[Math.floor(s/3600),Math.floor(s/60)%60,s%60,f].map(x=>pad(x)).join(":");
function timecode(n,c=clip){
  const base=rate(c);
  // VFR has no uniform frame grid. Index the frames that actually start in each second.
  const s=c.variable?Math.floor(c.pts[n]/1e6):Math.floor(n/base);
  const f=c.variable?n-firstAt(c.pts,s*1e6):n%base;
  return formatCode(s,f);
}
const stamp=us=>timecode(us>=duration?last+1:findFrame(us));
const isInt=Number.isInteger;
const copy = obj=> JSON.parse(JSON.stringify(obj));
const defaultKind = ({cut:"剪点",captions:"字幕",sample:"贴片","cutaway-sample":"空镜",overlay:"贴片",cutaways:"空镜",sound:"人声"})[root.stage] || "画面";
const blank=()=>({text:"",kind:defaultKind,shapes:[],frame:null,a:null,b:null,range:false,edit:null});
let notes=[], numbers=new Map(), drafts={}, positions={}, seq=0, selected=null, which=0, clip, d, t, last, duration, frame=0, ready=false;
let mode="pointer", ink=0, marksOn=true, tab="notes", sortByTime=true, filter="all", zoom=1, panX=0,panY=0;
let loop=null, dragging=null, drawing=null, desired=null, generation=0, broken=false, resumeKey=null;
let cueEdges=[],currentCue=null;
const activeNote=()=>notes.find(n=>n.id===selected && n.clip===clip.id);
const perClip=()=>notes.filter(n=>n.clip===clip.id);
const hasDraft=x=>!!(x && (x.text.trim()||x.shapes.length||x.edit));
const anchor=()=>d.frame ?? frame;
const mediaIds=root.clips.map(c=>c.sha256);
const isSample=v=>["sample","cutaway-sample"].includes(v.stage)&&v.clips.length>=2&&v.clips.every(c=>c.styleCode);
const sampling=isSample(root);
let styleChoice=null;
const snapshotOf=(rows,choice)=>JSON.stringify([rows,choice??null]);
const pack=()=>({schema:root.schema,review:root.id,stage:root.stage,media:mediaIds,notes,...(sampling?{styleChoice}:{})});
// Keep browser keys stable for pinned drafts and edits. Only public labels are renumbered.
const timeOrder=(a,b)=>a.clip-b.clip||a.a-b.a||a.frame-b.frame;
const numbering=rows=>new Map(rows.slice().sort(timeOrder).map((n,i)=>[n.id,i+1]));
const noteLabel=(id,map=numbers)=>"N"+pad(map.get(id),3);
let confirmedExport=null;
function validShapes(shapes) {
  return Array.isArray(shapes)&&shapes.length<=100&&shapes.every(s=>s && root.colors.includes(s.color)&&
    ["ellipse","rect","arrow","pen"].includes(s.type)&&Array.isArray(s.points)&&s.points.length>=2 &&
    s.points.length<=(s.type==="pen"?2048:2)&&s.points.every(p=>Array.isArray(p)&&p.length===2&&p.every(x=>Number.isFinite(x)&&x>=0&&x<=1)));
}
function check(doc,version=root) {
  if(doc?.schema!==root.schema || doc.review!==version.id || doc.stage!==version.stage ||
     JSON.stringify(doc.media)!==JSON.stringify(version.clips.map(c=>c.sha256))) throw Error("视频或审片版本不同，未导入");
  if(doc.styleChoice!=null&&(!isSample(version)||!isInt(doc.styleChoice)||!version.clips[doc.styleChoice-1]))
    throw Error("选款与本版样片不符，未导入");
  const ids=new Set();
  if(!Array.isArray(doc.notes)||doc.notes.length>3000) throw Error("批注格式不正确");
  for(const n of doc.notes) {
    const ts=version.clips[n.clip-1]?.pts;
    if(!ts || !isInt(n.clip) || typeof n.id!=="string" || !/^N\d{3,9}$/.test(n.id) || ids.has(n.id)
       || ![n.a,n.frame,n.b].every(isInt) || !(0<=n.a&&n.a<=n.frame&&n.frame<n.b&&n.b<ts.length)
       || ts[n.a]!==n.startUs || ts[n.b]!==n.endUs || ts[n.frame]!==n.atUs
       || !["open","resolved"].includes(n.status) || !root.categories.includes(n.kind)
       || typeof n.text!=="string" || n.text.length>4000 || !validShapes(n.shapes) || !(n.text.trim()||n.shapes.length))
      throw Error("批注内容、位置或圈注无效，未导入");
    ids.add(n.id);
  }
}
function resetSequence(){
  seq=Math.max(seq,0,...notes.map(n=>Number(n.id.slice(1))));
  numbers=numbering(notes);
}
function syncState(ok){
  $("sync").textContent=ok?"本机已暂存":"暂存不可用，请导出";
  $("sync").classList.toggle("dirty",!ok);
  $("foot").querySelector("span").textContent=ok?"草稿留在本机，导出批注后交给 AI":"浏览器暂存不可用，离开前请导出批注";
}
function restore() {
  try {
    resumeKey=localStorage.getItem(storageKey);
    if(resumeKey){
      const doc=JSON.parse(resumeKey);check(doc);
      notes=doc.notes;seq=Number.isSafeInteger(doc.seq)?doc.seq:0;resetSequence();
      styleChoice=doc.styleChoice??null;
      if(doc.exportConfirmed)confirmedExport=snapshotOf(notes,styleChoice);
      which=clamp(isInt(doc.which)?doc.which:0,0,root.clips.length-1);
      positions=doc.positions||{};
      for(const c of root.clips){
        const x=doc.drafts?.[c.id];
        if(x && typeof x.text==="string"&&x.text.length<=4000&&validShapes(x.shapes)&&root.categories.includes(x.kind)
           && (x.frame===null||[x.a,x.frame,x.b].every(isInt)&&0<=x.a&&x.a<=x.frame&&x.frame<x.b&&x.b<c.pts.length))
          drafts[c.id]=x;
      }
    }
    syncState(true);
  } catch(err) { broken=true;syncState(false);toast("本机暂存无法读取，请保留已有批注文件"); }
}
function save(){
  if(clip) positions[clip.id]=frame;
  try {
    if(broken) return;
    if(localStorage.getItem(storageKey)!==resumeKey){
      broken=true;syncState(false);toast("另一个窗口已修改此页。当前批注请单独导出，避免覆盖。");return;
    }
    const raw=JSON.stringify({...pack(),seq,which,drafts,positions,savedAt:Date.now(),
      exportConfirmed:confirmedExport!==null&&confirmedExport===snapshotOf(notes,styleChoice)});
    localStorage.setItem(storageKey,raw); resumeKey=raw;syncState(true);
  }catch {syncState(false);}
}
window.addEventListener("pagehide",save);
document.addEventListener("visibilitychange",()=>{if(document.hidden){stopPreview();v.pause();save();}});
$("project").textContent=root.title+(root.revision>1?" · V"+root.revision:"");
$("stage").textContent=root.stageName;
document.title=root.title+" · 审核工作台";
root.categories.forEach(k=>$("category").add(new Option(k,k)));
root.clips.forEach(c=>$("clips").add(new Option(c.name,c.id)));
// Only the separate "选用" action records a choice. Comparing alternatives keeps the frame.
function showStyles(){
  if(!sampling)return;
  const chosen=root.clips[styleChoice-1],current=styleChoice===clip.id;
  for(const [i,b] of [...$("styleTabs").children].entries()){
    b.setAttribute("aria-pressed",String(i===which));
    b.classList.toggle("picked",i+1===styleChoice);
  }
  $("styleState").textContent=chosen?"已选 "+chosen.styleCode+" 款":"同帧对比";
  $("chooseStyle").textContent=current?"取消选择":(chosen?"改选 ":"选用 ")+clip.styleCode+" 款";
  $("chooseStyle").setAttribute("aria-pressed",String(current));
}
if(sampling){
  $("clipBar").classList.add("sampling");
  $("styleBar").hidden=false;
  root.clips.forEach((c,i)=>{
    const b=button("预览 "+c.styleCode+" 款 · "+c.name,null,()=>{
      if(i===which)return;
      loadClip(i,frame);
    },"styleTab");
    b.append(el("b","",c.styleCode),el("span","",c.name));
    $("styleTabs").append(b);
  });
  $("chooseStyle").onclick=()=>{
    if(!ready)return;
    v.pause();
    styleChoice=styleChoice===clip.id?null:clip.id;
    showStyles();save();
    toast(styleChoice?"已选 "+clip.styleCode+" 款。点「导出给 AI」或直接在对话里说选哪款。":"已取消选款");
  };
}
function count(){
  $("total").textContent=notes.length||"";
  $("count").textContent=perClip().length;
  root.clips.forEach((c,i)=>{
    const n=notes.filter(x=>x.clip===c.id&&x.status==="open").length;
    $("clips").options[i].textContent=pad(c.id)+"   "+c.name+(n?"   ·   "+n+" 条待改":"");
  });
}
function findFrame(us) {
  let a=0,b=t.length-1;
  while(a+1<b){const m=(a+b)>>1;if(t[m]<=us)a=m;else b=m;}
  return Math.min(last,a);
}
// One continuous preview per overlapping context window. Actual display times, not a rounded fps.
let reviewRun=null;
function stopRun(){
  if(!reviewRun)return;
  reviewRun=null;runButtons();
}
function runButtons(){
  const box=$("locations");
  box.replaceChildren();
  if(reviewRun){
    box.append(button("停止串看", "pause",()=>{v.pause();stopRun();},"run active","停止回看"),
               el("span","",reviewRun.name));
    return;
  }
  if(!$("shotNav")){
    const counts=new Map();
    for(const c of clip.cues)if(c.layer)counts.set(c.layer,(counts.get(c.layer)||0)+1);
    for(const [layer,count] of counts){
      const name=layer==="贴片"?"花字与贴片":layer;
      box.append(button("按时间串看全部"+name+"，含切点前后各一秒","play",
        ()=>playParts(clip.cues.filter(c=>c.layer===layer),name),"run","串看"+name+" "+count));
    }
  }
  if(!box.childElementCount)box.textContent="仅供定位，点击回看";
}
function playParts(parts,name){
  if(!ready||!parts.length)return;
  stopPreview();loopOff();
  const windows=[];
  for(const c of parts){
    const a=findFrame(t[c.frame]-1000000), b=findFrame(c.end+999999)+1;
    const prev=windows.at(-1);
    if(prev && prev.b>=a)prev.b=Math.max(prev.b,b);
    else windows.push({a,b});
  }
  reviewRun={windows,name};
  runButtons();seek(windows[0].a,false);startPlaying();
}
function advanceRun(us){
  if(!reviewRun||us<t[reviewRun.windows[0].b])return false;
  const {windows}=reviewRun, end=windows.shift().b;
  if(windows.length)seek(windows[0].a,false);
  else seek(end-1);
  return true;
}
function cueTools(c,line,top,query){
  if($("shotNav")&&c.layer)return;
  const jumpTo=(n,title,text,cls="goFrame")=>button(title+" · "+timecode(n),null,()=>seek(n),cls,text);
  if(c.layer){
    top.querySelector(".label").textContent=c.layer;
    top.insertBefore(button("连看这一段和前后各一秒","play",()=>playParts([c],"本段衔接"),"run","看衔接"),top.querySelector(".spacer"));
  }
  if(c.type==="配乐"||c.type==="音效"){
    const links=el("div","soundLinks");
    if(isInt(c.action))links.append(jumpTo(c.action,"画面动作","动作 "+timecode(c.action)));
    if(c.until>c.frame+1)links.append(jumpTo(c.until-1,"声音末帧","末帧 "+timecode(c.until-1)));
    if(links.childElementCount)line.append(links);
  }
  if(!c.actions?.length&&!isInt(c.dense)&&!c.detail)return;
  const detail=el("details","actions");
  detail.onclick=e=>e.stopPropagation();
  const title=el("summary","",c.actions?.length?c.actions.length+" 个动作":"画面说明");
  if(isInt(c.dense))title.append(jumpTo(c.dense,"最密帧","最密帧"));
  detail.append(title);
  if(c.detail)detail.append(el("p","",c.detail));
  for(const a of c.actions||[]){
    const row=el("div","actionRow");
    row.append(el("span","",a.label),jumpTo(a.show,"动作出场","出场","goFrame showAt"),
               jumpTo(a.done,"动作落定","落定","goFrame doneAt"));
    detail.append(row);
  }
  detail.open=!!query&&!c.label.toLowerCase().includes(query);
  line.append(detail);
}
function loopOff(){ stopRun();loop=null; $("loop").classList.remove("active"); $("loop").setAttribute("aria-pressed","false"); }
function showError(message){$("error").hidden=!message; $("error").textContent=message;}
function playState(){
  $("play").replaceChildren(icon(v.paused?"play":"pause"));
  $("play").setAttribute("aria-pressed",String(!v.paused));
}
function loadClip(index,compareFrame){
  if(clip){v.pause();save();}
  stopPreview();
  if(preview.hasAttribute("src")){preview.removeAttribute("src");preview.load();}
  generation++;const current=generation;
  which=index;clip=root.clips[index]; t=clip.pts;last=t.length-2;duration=t.at(-1);
  d=drafts[clip.id] ||= blank();
  ready=false; frame=0; desired=null;selected=null;showError("");loopOff();
  drawing=null;dragging=null;pendingScrub=null;zoom=1;panX=panY=0;marksOn=true;
  setMarks(true);
  $("clips").value=clip.id;$("num").textContent=pad(index+1)+" / "+pad(root.clips.length);
  $("clipName").textContent=clip.name;showStyles();
  $("prevClip").disabled=index===0;$("nextClip").disabled=index===root.clips.length-1;
  const [w,h]=clip.size, [fnum,fden=1]=clip.fps.split("/").map(Number);
  const aspect = [[9,16],[16,9],[4,3]].find(([x,y])=>Math.abs(w/h-x/y)<.008);
  $("technical").textContent=(aspect?aspect.join("∶")+"   ·   ":"")+ w+" × "+h+"   ·   "+ (clip.variable?"可变帧率":+(fnum/fden).toFixed(3)+" fps");
  $("duration").textContent=timecode(last+1);
  $("timeHelp").textContent=(clip.variable?"末段为这一秒内从 0 开始的实际帧序号。":
    "末段从 00 到 "+pad(rate(clip)-1)+"。")+"也支持分秒（01:12.500）、总秒数（72.5）或帧号（#120）。";
  $("markCount").textContent=clip.cues.length||"";
  runButtons();
  cueEdges=clip.cues.flatMap(c=>[t[c.frame], c.end-(c.type==="字幕"?500:0)]).sort((a,b)=>a-b);
  $("frameBase").textContent=clip.offset!==undefined?"主轨起点 "+timecode(clip.offset):"悬停预览 · 点击或拖动定位";
  $("track").setAttribute("aria-valuemax",last);
  art.setAttribute("viewBox","0 0 "+w+" "+h);
  $("film").replaceChildren(...clip.strip.map(data=>{const im=el("img");im.alt="";im.src="data:image/jpeg;base64,"+data;return im;}));
  $("query").value="";filter="all";
  setMode("pointer");resize(); form(); drawTimeline(); setTab("notes"); renderFrame(0); playState();
  v.onerror=()=>{if(current===generation){
    ready=false;showError("未能播放本版视频。请确认网页和原视频的相对位置未变，并用支持此编码的本机浏览器打开。");form();
  }};
  v.onloadedmetadata=()=>{
    if(current!==generation)return;
    if(Math.abs(v.videoWidth/w-1)>.006||Math.abs(v.videoHeight/h-1)>.006||
       !Number.isFinite(v.duration)|| Math.abs(v.duration-duration/1e6)>.25){
      showError("视频尺寸或时长与审阅版不一致，已停止标注。请核对是否换了文件，检查原片声画尾点，校正后再生成工作台。");form();return;
    }
    ready=true;
    if(matchMedia("(any-hover: hover)").matches)preview.src=clip.src;
    v.playbackRate=Number($("speed").value);
    const saved=positions[clip.id];
    seek(compareFrame ?? d.frame ?? (isInt(saved)?saved:0));
    form();save();
  };
  v.src=clip.src;
}
function renderFrame(n) {
  frame=clamp(n,0,last);
  const code=timecode(frame);
  if(skim===null)$("seekTo").textContent=code;
  const absolute="第 "+frame+" 帧";
  $("frame").lastElementChild.textContent=absolute;
  $("frame").title="按帧号跳转 · "+absolute;
  $("frame").setAttribute("aria-label",$("frame").title);
  $("head").style.left=(t[frame]/duration*100)+"%";
  track.setAttribute("aria-valuenow",frame);
  track.setAttribute("aria-valuetext",code);
  position();
  draw();
  if(tab==="marks")updateCues();
}
// Seek inside the frame interval so exact boundary rounding cannot select its predecessor.
const seekTime=n=>(t[n]+(t[n+1]-t[n])*.42)/1e6;
function seek(n, pause=true){
  if(!ready||!isInt(n))return;
  if(pause)stopPreview(n);
  if(pause){v.pause();loopOff();}
  pendingScrub=null;
  n=clamp(n,0,last);
  desired=n;
  v.currentTime=seekTime(n);
  renderFrame(n);
}
function step(delta){seek(frame+delta);}
function update(nowUs){
  if(!ready || v.seeking || v.paused)return;
  if(advanceRun(nowUs))return;
  if(loop && nowUs>=t[loop.b]){seek(loop.a,false);return;}
  const n=findFrame(nowUs);
  if(n!==frame)renderFrame(n);
}
function ticking(){
  if(v.paused||v.ended)return;
  if(!v.requestVideoFrameCallback)update(Math.round(v.currentTime*1e6));
  if(loop && !v.seeking && v.currentTime>=t[loop.b]/1e6)seek(loop.a,false);
  raf=requestAnimationFrame(ticking);
}
let raf=0, vfc=0;
function frames(_,meta){
  if(!v.paused){
    update(Math.round(meta.mediaTime*1e6));
    vfc=v.requestVideoFrameCallback(frames);
  }
}
function startPlaying(){
  if(!ready)return;
  if(frame===last&&!loop&&!reviewRun)seek(0,false);
  v.play().catch(e=>{if(e.name!=="AbortError")toast("请检查本机视频播放权限和编码");});
}
function togglePlay(){
  if(!ready)return;
  if(!v.paused){v.pause();return;}
  if(loop && (frame<loop.a||frame>=loop.b))seek(loop.a,false);
  startPlaying();
}
v.onplay=()=>{
  playState();cancelAnimationFrame(raf);ticking();
  if(v.requestVideoFrameCallback){v.cancelVideoFrameCallback(vfc);vfc=v.requestVideoFrameCallback(frames);}
};
v.onpause=()=>{
  playState();
  if(ready&&!v.seeking){
    if(!v.ended)seek(frame,false);
    save();
  }
};
v.onended=()=>{
  if(reviewRun){seek(last);return;}
  if(loop){seek(loop.a,false);startPlaying();}else renderFrame(last);
};
v.onseeked=()=>{
  if(!ready||desired===null||v.seeking)return;
  if(skim===null)surface.classList.remove("previewing");
  if(pendingScrub!==null){seek(pendingScrub);return;}
  const actual=findFrame(Math.round(v.currentTime*1e6));
  if(v.paused&&actual!==desired) {
    showError("播放器定位与目标帧不符，请检查审片文件。");ready=false;form();
  }
  desired=null;
};
$("play").onclick=togglePlay;$("back").onclick=()=>step(-1);$("forward").onclick=()=>step(1);
$("speed").onchange=()=>{v.playbackRate=Number($("speed").value);$("speedText").textContent=v.playbackRate+"×";};
$("mute").onclick=()=>{v.muted=!v.muted;$("mute").replaceChildren(icon(v.muted?"muted":"sound"));};
$("clips").onchange=()=>loadClip(Number($("clips").value)-1);
$("prevClip").onclick=()=>{if(which>0)loadClip(which-1);};
$("nextClip").onclick=()=>{if(which+1<root.clips.length)loadClip(which+1);};
function jump(byFrame=false){
  if(!ready)return;
  stopPreview();v.pause();$("invalid").textContent="";
  $("destination").value=byFrame?"#"+frame:timecode(frame);
  $("jump").showModal();$("destination").select();
}
$("seekTo").onclick=()=>jump();
$("frame").onclick=()=>jump(true);
$("jump").querySelector("form").onsubmit=e=>{
  e.preventDefault();
  const raw=$("destination").value.trim().replace(/[：∶]/g,":");
  let target;
  if(/^#\d+$/.test(raw))target=Number(raw.slice(1));
  else if(/^\d+:\d{1,2}:\d{1,2}:\d+$/.test(raw)){
    const [h,m,s,f]=raw.split(":").map(Number), sec=(h*60+m)*60+s;
    if(m<60&&s<60){
      if(clip.variable){
        const n=firstAt(t,sec*1e6)+f;
        if(n<=last&&t[n]<(sec+1)*1e6)target=n;
      }else if(f<rate(clip))target=sec*rate(clip)+f;
    }
  }
  else if(/^(?:\d+:){0,2}\d+(?:\.\d{1,6})?$/.test(raw)){
    const parts=raw.split(":").map(Number);
    const us=Math.round(parts.reduce((v,n)=>v*60+n,0)*1e6);
    // Retyping the displayed millisecond must not jump back one frame.
    if(us<duration && parts.slice(1).every(n=>n<60)) target=findFrame(us+500);
  }
  if(!isInt(target)||target<0||target>last){$("invalid").textContent="请检查时码，最后一帧为 "+timecode(last);return;}
  $("jump").close();seek(target);
};
// The drawable rectangle is exactly the displayed picture, never the surrounding matte.
function resize(){
  if(!clip)return;
  const area=$("workarea"), aw=area.clientWidth, ah=area.clientHeight;
  const [w,h]=clip.size, scale=Math.min(aw/w,ah/h)*zoom;
  const sw=w*scale, sh=h*scale, dx=Math.max(0,(sw-aw)/2), dy=Math.max(0,(sh-ah)/2);
  panX=clamp(panX,-dx,dx);panY=clamp(panY,-dy,dy);
  Object.assign(surface.style,{width:sw+"px",height:sh+"px",left:((aw-sw)/2+panX)+"px",top:((ah-sh)/2+panY)+"px"});
  $("resetZoom").textContent=Math.round(zoom*100)+"%";
  $("zoomOut").disabled=zoom===1;$("zoomIn").disabled=zoom===4;
  surface.classList.toggle("move",zoom>1&&mode==="pointer");
  draw();ruler();
}
function magnify(z){
  zoom=clamp(z,1,4);resize();
  if(zoom>1)tip("按 V 拖动画面，再选择标注工具");
}
$("zoomIn").onclick=()=>magnify(zoom+.5);
$("zoomOut").onclick=()=>magnify(zoom-.5);
$("resetZoom").onclick=()=>magnify(1);
function expand(){
  const on=document.body.classList.toggle("focused");
  $("expand").replaceChildren(icon(on?"collapse":"expand"));resize();
}
$("expand").onclick=expand;
new ResizeObserver(resize).observe($("workarea"));
function tip(text){
  clearTimeout(tip.timer);
  $("hint").textContent=text;$("hint").hidden=false;
  tip.timer=setTimeout(()=>$("hint").hidden=true,1700);
}
function setMode(next) {
  mode=next;
  if(mode!=="pointer") {v.pause();setMarks(true);}
  for(const b of all("[data-tool]")){
    b.classList.toggle("active",mode===b.dataset.tool);
    b.setAttribute("aria-pressed",String(mode===b.dataset.tool));
  }
  surface.classList.toggle("draw",mode!=="pointer");
  surface.classList.toggle("move",mode==="pointer"&&zoom>1);
  $("colour").firstElementChild.style.background=root.colors[ink];
}
for(const b of all("[data-tool]")) b.onclick=()=>setMode(b.dataset.tool);
$("colour").onclick=()=>{ink=(ink+1)%root.colors.length;setMode(mode);tip("画笔颜色 · "+["珊瑚红","柠檬黄","薄荷绿","白色"][ink]);};
function setMarks(on){
  marksOn=on;art.style.visibility=on?"visible":"hidden";
  $("hideMarks").replaceChildren(icon(on?"eye":"hidden"));
  $("hideMarks").setAttribute("aria-pressed",String(!on));
}
$("hideMarks").onclick=()=>{setMarks(!marksOn);tip(marksOn?"已显示圈注":"圈注已隐藏");};
function uv(e){
  const r=surface.getBoundingClientRect();
  return [clamp((e.clientX-r.left)/r.width,0,1),clamp((e.clientY-r.top)/r.height,0,1)].map(x=>Number(x.toFixed(6)));
}
function drawShape(s,target=art,size=clip.size){
  const [w,h]=size, pts=s.points.map(([x,y])=>[x*w,y*h]);
  const [[x,y],[u,v]]=pts, dx=u-x,dy=v-y;
  const weight=Math.max(w,h)/(target===art?270:66);
  let type,attrs;
  if(s.type==="ellipse"){
    type="ellipse"; attrs={cx:(x+u)/2,cy:(y+v)/2,rx:Math.abs(dx)/2,ry:Math.abs(dy)/2};
  } else if(s.type==="rect"){
    type="rect";attrs={x:Math.min(x,u),y:Math.min(y,v),width:Math.abs(dx),height:Math.abs(dy)};
  } else {
    type="path";let line="M"+pts.map(p=>p.join(" ")).join("L");
    if(s.type==="arrow"){
      const angle=Math.atan2(dy,dx), len=Math.min(weight*5,Math.hypot(dx,dy)*.48);
      for(const a of [angle-.52,angle+.52])line+="M"+u+" "+v+"L"+(u-len*Math.cos(a))+" "+(v-len*Math.sin(a));
    }
    attrs={d:line};
  }
  for(const [color,width] of [["#10182099",weight*1.48],[s.color,weight]]){
    target.append(svg(type,{...attrs,fill:"none",stroke:color,"stroke-width":width,"stroke-linecap":"round","stroke-linejoin":"round"}));
  }
}
function draw(){
  art.replaceChildren();
  if(!d)return;
  const n = d.frame!==null ? d : activeNote();
  if(n && frame===n.frame)n.shapes.forEach(s=>drawShape(s));
  if(drawing?.shape)drawShape(drawing.shape);
}
function pinAnchor(){
  if(d.frame===null){selected=null;d.frame=d.a=frame;d.b=frame+1;highlight();paintRange();}
}
function releaseAnchor(){
  if(!hasDraft(d)&&!d.range && !drawing){d.a=d.b=d.frame=null;}
}
function finishStroke(e,cancel=false){
  const drag=drawing;
  if(!drag||e.pointerId!==drag.id)return;
  if(!cancel)moveStroke(e);
  drawing=null;
  if(surface.hasPointerCapture(e.pointerId))surface.releasePointerCapture(e.pointerId);
  if(!drag.shape){
    if(!cancel&&!drag.moved)togglePlay();
    return;
  }
  const pts=drag.shape.points;
  const box=surface.getBoundingClientRect();
  const dx=Math.abs(pts[0][0]-pts[1][0])*box.width,dy=Math.abs(pts[0][1]-pts[1][1])*box.height;
  const visible=drag.shape.type==="pen"?drag.moved:drag.shape.type==="arrow"?dx+dy>=6:Math.min(dx,dy)>=3;
  if(!cancel && visible){
    d.shapes.push(drag.shape);setTab("notes");
    if(!d.text)tip("已标记，可继续圈画或写批注");
  }
  releaseAnchor();draw();save();position();
}
function moveStroke(e){
  if(!drawing||e.pointerId!==drawing.id)return;
  const dx=e.clientX-drawing.x,dy=e.clientY-drawing.y;
  if(Math.abs(dx)+Math.abs(dy)>4)drawing.moved=true;
  if(!drawing.shape){
    if(zoom>1){panX=drawing.left+dx;panY=drawing.top+dy;resize();}
    return;
  }
  const p=uv(e), s=drawing.shape;
  if(s.type==="pen" && s.points.length<2048){
    if(s.points.length===2 && s.points[0]===s.points[1])s.points.pop();
    s.points.push(p);
  } else s.points[s.points.length-1]=p;
  draw();
}
surface.onpointerdown=e=>{
  if(!ready||e.button!==0||drawing||dragging)return;
  e.preventDefault();
  const action={id:e.pointerId,x:e.clientX,y:e.clientY,left:panX,top:panY,moved:false};
  if(mode!=="pointer"){
    v.pause();loopOff();
    if(d.frame!==null&&d.frame!==frame){
      if(d.shapes.length){seek(d.frame);toast("已回到圈注帧。标别处请先保存这条批注。");return;}
      reanchor();
    }
    if(d.shapes.length>=100){toast("单条批注最多 100 处标记");return;}
    const p=uv(e); pinAnchor();setMarks(true);
    action.shape={type:mode,color:root.colors[ink],points:[p,p]};
  }
  drawing=action;surface.setPointerCapture(e.pointerId);draw();
};
surface.onpointermove=moveStroke;
surface.onpointerup=e=>finishStroke(e);
surface.onpointercancel=e=>finishStroke(e,true);
surface.onlostpointercapture=e=>finishStroke(e,true);
$("undo").onclick=()=>{
  if(!d.shapes.length)return;
  d.shapes.pop();releaseAnchor();draw();position();save();
};
function position(){
  const n=anchor();
  $("anchor").lastChild.textContent=timecode(n)+(clip.offset!==undefined?"  ·  主轨 "+timecode(n+clip.offset):"");
  $("reanchor").hidden=!ready||d.frame===null||d.frame===frame;
  $("point").classList.toggle("active",!d.range);$("range").classList.toggle("active",d.range);
  $("bounds").hidden=!d.range;
  if(d.range){
    $("in").querySelector("span").textContent="起 "+timecode(d.a);
    $("out").querySelector("span").textContent="止 "+timecode(d.b-1);
  }
  $("drawCount").textContent=d.shapes.length?d.shapes.length+" 处标记":"";
  $("undo").disabled=!d.shapes.length;
  $("clearNote").hidden=!(hasDraft(d)||d.range);
  $("add").disabled=!ready||!(d.text.trim()||d.shapes.length)||!!drawing;
  $("add").textContent=d.edit?"保存修改":"添加批注";
  $("captionTitle").textContent=d.edit?"编辑 "+noteLabel(d.edit):"新批注";
}
function form(){
  if(sampling)$("chooseStyle").disabled=!ready;
  $("message").value=d.text;
  $("category").value=d.kind;$("categoryName").textContent=d.kind;
  for(const id of ["message","range","point","in","out","play","back","forward","loop","anchor"])$(id).disabled=!ready;
  position();
}
function reanchor(){
  if(!ready)return;
  v.pause();d.frame=frame;
  if(d.range){d.a=Math.min(frame,d.a);d.b=Math.max(frame+1,d.b);}
  else{d.a=frame;d.b=frame+1;}
  position();draw();paintRange();save();
}
$("anchor").onclick=()=>seek(anchor());
$("reanchor").onclick=()=>{
  if(d.shapes.length)ask("移动圈注到当前帧？","保留所有圈注的画面坐标，批注会移到 "+timecode(frame)+"。","移动",reanchor);
  else reanchor();
};
function point(){
  d.range=false;
  if(d.frame!==null){d.a=d.frame;d.b=d.frame+1;}
  releaseAnchor();loopOff();position();paintRange();save();
}
function range(a,b,notify=true){
  if(!ready)return;
  loopOff();v.pause();
  if(d.frame===null){pinAnchor();d.frame=a;}
  if(d.shapes.length && (d.frame<a||d.frame>=b)){
    a=Math.min(a,d.frame);b=Math.max(b,d.frame+1);
    if(notify)toast("已保留圈注所在帧，调整定位可用「用当前帧」");
  }
  d.range=true;d.frame=clamp(d.frame,a,b-1);d.a=a;d.b=b;
  position();paintRange();draw();
}
function bound(start){
  if(!ready)return;
  setTab("notes");
  if(start)range(frame,Math.max(frame+1,d.b||0));
  else range(Math.min(frame,d.a??frame),frame+1);
  save();tip(start?"已设起点，移动到结尾后按 O":"已设终点，包含当前帧");
}
$("point").onclick=point;
$("range").onclick=()=>{if(!d.range){range(anchor(),anchor()+1);save();tip("已设起点，定位到结尾后点「止」或按 O");}};
$("in").onclick=()=>bound(true);$("out").onclick=()=>bound(false);
function bounds(){
  if(d.range)return d;
  if(d.frame!==null)return null;
  const n=activeNote();return n&&n.b>n.a+1?n:null;
}
function paintRange(){
  const n=bounds(), region=$("region");
  region.hidden=!n;
  if(n){region.style.left=t[n.a]*100/duration+"%";region.style.width=(t[n.b]-t[n.a])*100/duration+"%";}
}
function runLoop(){
  stopRun();
  if(!ready)return;
  if(loop){loopOff();return;}
  const n=bounds();
  if(n && n.b-n.a>1){loop={a:n.a,b:n.b};}
  else{
    const center=d.frame??activeNote()?.frame??frame;
    loop={a:findFrame(t[center]-1000000),b:findFrame(t[center]+1000000)+1};
    tip("循环回看前后各一秒");
  }
  $("loop").classList.add("active");$("loop").setAttribute("aria-pressed","true");
  seek(loop.a,false);startPlaying();
}
$("loop").onclick=runLoop;
function ruler(){
  const width=track.clientWidth;
  if(!clip||!width)return;
  const ticks=$("ticks"),base=rate(clip);
  const total=clip.variable?duration/1e6:(last+1)/base;
  const minStep=total*100/width;
  const steps=[1,2,5,10,15,20,30,60,120,300,600,900,1800,3600];
  const fractions=[1,2,3,5,10,12,15,20,24,25,30,40,50,60].filter(n=>n<base).map(n=>n/base);
  const gap=fractions.concat(steps).find(s=>s>=minStep)||Math.ceil(minStep/3600)*3600;
  const minor=gap*width/total>150?10:5;
  ticks.replaceChildren();
  let lastEnd=-1;
  for(let i=0;i*gap<total*minor;i++){
    const sec=i*gap/minor, major=i%minor===0;
    const n=clip.variable?firstAt(t,Math.round(sec*1e6)):Math.round(sec*base);
    if(major&&n>last)continue;
    const x=(major?t[n]/duration:sec/total)*width;
    const tick=el("i",major?"major":"");
    tick.style.left=x+"px";
    if(major){
      const left=x+84<=width?x+4:x-84;
      if(left>lastEnd){
        const label=el("span","",timecode(n));
        label.style.left=(left-x)+"px";
        tick.append(label);lastEnd=left+84;
      }
    }
    ticks.append(tick);
  }
}
function drawTimeline(){
  ruler();paintRange();
  const pins=$("pins");pins.replaceChildren();
  for(const n of perClip().sort(timeOrder)){
    const b=button(noteLabel(n.id)+" · "+timecode(n.frame)+"  "+n.text,null,()=>openNote(n),"",String(numbers.get(n.id)));
    b.style.left=clamp(t[n.frame]/duration*100,1,99)+"%";
    b.dataset.note=n.id;b.classList.toggle("done",n.status==="resolved");
    if(n.b>n.a+1){
      const s=el("span","span");s.style.left=t[n.a]/duration*100+"%";s.style.width=(t[n.b]-t[n.a])/duration*100+"%";
      pins.append(s);
    }
    pins.append(b);
  }
  highlight();
}
// The silent preview never seeks the main movie or changes a note, range or loop.
let skim=null, previewRaf=0, pendingScrub=null;
function stopPreview(target){
  if(skim===null){surface.classList.remove("previewing");return;}
  // Keep the matching preview visible until the main decoder catches up on click.
  const hold=target===skim&&!preview.seeking&&findFrame(Math.round(preview.currentTime*1e6))===target;
  skim=null;
  cancelAnimationFrame(previewRaf);previewRaf=0;
  $("skimmer").hidden=$("hoverTime").hidden=true;
  if(!hold)surface.classList.remove("previewing");
  $("seekTo").classList.remove("skimming");
  $("seekTo").textContent=timecode(frame);
}
function requestPreview(){
  if(skim===null||previewRaf||preview.seeking||preview.readyState<1)return;
  previewRaf=requestAnimationFrame(()=>{
    previewRaf=0;
    if(skim===null||preview.seeking||preview.readyState<1)return;
    if(preview.readyState>=2&&findFrame(Math.round(preview.currentTime*1e6))===skim){
      surface.classList.add("previewing");
    }else preview.currentTime=seekTime(skim);
  });
}
preview.onloadedmetadata=requestPreview;
preview.onseeked=()=>{
  if(skim===null||preview.seeking||!ready)return;
  surface.classList.add("previewing");
  if(findFrame(Math.round(preview.currentTime*1e6))!==skim)requestPreview();
};
preview.onerror=()=>{
  if(skim!==null){stopPreview();toast("此视频无法悬停预览，仍可点击或拖动定位");}
};
function trackPosition(e){
  const r=track.getBoundingClientRect();
  return clamp((e.clientX-r.left)/r.width,0,1);
}
const frameAtPosition=fraction=>findFrame(Math.round(duration*fraction));
function hover(e){
  if(e.pointerType==="touch"||e.buttons||drawing||!ready){stopPreview();return;}
  const pin=e.target.closest("button[data-note]");
  const fraction=trackPosition(e);
  const n=pin?notes.find(row=>row.id===pin.dataset.note).frame:frameAtPosition(fraction);
  const pos=(pin?t[n]/duration:fraction)*track.clientWidth;
  $("skimmer").hidden=$("hoverTime").hidden=false;
  $("skimmer").style.left=pos+"px";
  $("hoverTime").style.left=clamp(pos,48,track.clientWidth-48)+"px";
  if(n===skim)return;
  skim=n;
  $("hoverTime").textContent=$("seekTo").textContent=timecode(n);
  $("seekTo").classList.add("skimming");
  if(!preview.hasAttribute("src"))preview.src=clip.src;
  requestPreview();
}
// Coalesce moves while the decoder is busy. Always land on the release position.
function scrub(e){
  const n=frameAtPosition(trackPosition(e));
  if(n===frame)return;
  if(v.seeking){pendingScrub=n;renderFrame(n);}
  else seek(n);
}
track.onpointerdown=e=>{
  if(!ready || e.button!==0 || e.target.closest("button") || drawing || dragging)return;
  dragging={id:e.pointerId};
  track.setPointerCapture(e.pointerId);
  seek(frameAtPosition(trackPosition(e)));
};
track.onpointermove=e=>{
  if(!dragging)hover(e);
  else if(ready&&e.pointerId===dragging.id)scrub(e);
};
track.onpointerup=track.onpointercancel=track.onlostpointercapture=e=>{
  if(dragging?.id!==e.pointerId)return;
  if(e.type==="pointerup"&&ready)scrub(e);
  dragging=null;
  if(pendingScrub!==null)seek(pendingScrub);
  save();
};
track.onpointerleave=stopPreview;
window.addEventListener("blur",stopPreview);
// Drafts are per clip. Only explicitly added notes enter the handoff.
function setTab(next){
  tab=next;const isNotes=next==="notes";
  if(isNotes&&reviewRun){v.pause();stopRun();}
  $("notesTab").classList.toggle("active",isNotes);$("marksTab").classList.toggle("active",!isNotes);
  $("form").hidden=$("filters").hidden=$("sort").hidden=!isNotes;
  $("locations").hidden=isNotes;
  if(!isNotes)$("finder").hidden=false;
  else if(!$("query").value)$("finder").hidden=true;
  renderList();
}
function clearDraft(){
  d=drafts[clip.id]=blank();selected=null;loopOff();form();paintRange();highlight();draw();save();
}
function safeChange(fn){
  if(hasDraft(d))ask("放弃尚未保存的修改？","当前输入和未保存的圈注会被清除。已添加的批注不受影响。","放弃草稿",fn);
  else fn();
}
function openNote(n,edit=false,replay=false){
  safeChange(()=>{
    clearDraft();
    selected=n.id;
    if(edit){
      d=drafts[clip.id]={frame:n.frame,a:n.a,b:n.b,range:n.b-n.a>1,shapes:copy(n.shapes),text:n.text,kind:n.kind,edit:n.id};
      selected=null;
    }
    if(tab!=="notes"||$("query").value||filter!=="all"&&filter!==n.status){
      filter="all";$("query").value="";setTab("notes");
    }
    setMarks(true);zoom=1;resize();seek(n.frame);draw();form();highlight();paintRange();save();
    if(edit){$("message").focus();return;}
    $("list").querySelector(".entry.focus")?.scrollIntoView({block:"nearest"});
    if(replay)runLoop();
  });
}
function highlight(){
  for(const b of $("pins").children)b.classList.toggle("chosen",b.dataset.note===selected);
  if(tab==="notes")for(const e of $("list").children)e.classList.toggle("focus",e.dataset.note===selected);
}
function setResolved(n){
  if(d.edit===n.id){toast("请先保存当前修改");return;}
  n.status=n.status==="open"?"resolved":"open";renderList();drawTimeline();save();
}
function removeNote(n){
  if(d.edit===n.id){toast("请先完成或取消编辑");return;}
  ask("删除批注 "+noteLabel(n.id)+"？","这会一并移除本条圈注，其他批注将按时间重新编号。","删除",()=>{
    notes=notes.filter(x=>x.id!==n.id);
    numbers=numbering(notes);
    if(selected===n.id)selected=null;
    position();renderList();drawTimeline();draw();save();
  });
}
function empty(title,msg){
  const box=el("div","empty");
  const s=svg("svg",{viewBox:"0 0 96 76",fill:"none","aria-hidden":"true"});
  s.append(svg("circle",{cx:46,cy:38,r:33,fill:"#edf6f1"}),
    svg("path",{d:"M21 22c0-5 3-8 8-8h37c5 0 8 3 8 8v24c0 5-3 8-8 8H43l-12 9v-9h-2c-5 0-8-3-8-8Z",fill:"#fff",stroke:"#80b1a0","stroke-width":1.6}),
    svg("path",{d:"M33 27h25M33 35h17M33 43h11",stroke:"#80b1a0","stroke-width":3,"stroke-linecap":"round"}),
    svg("path",{d:"m52 47 19-21 6 6-19 21-9 3Z",fill:"#c6edc7",stroke:"#136b57","stroke-width":1.9,"stroke-linejoin":"round"}),
    svg("path",{d:"m68 30 6 6M12 32H5m3.5-3.5v7m71 19h8m-4-4v8",stroke:"#136b57","stroke-width":1.8,"stroke-linecap":"round"}));
  box.append(s,el("strong","",title),el("p","",msg));$("list").append(box);
}
function cueActive(c){
  return c.frame<=frame && t[frame]+(c.type==="字幕"?500:0)<c.end;
}
function updateCues(){
  // Re-evaluate visible rows only when a cue starts or ends, even when seeking back.
  let lo=0,hi=cueEdges.length;
  while(lo<hi){const m=(lo+hi)>>1;if(cueEdges[m]<=t[frame])lo=m+1;else hi=m;}
  if(currentCue===lo)return;
  currentCue=lo;
  for(const item of $("list").children)if(item._cue)item.classList.toggle("focus",cueActive(item._cue));
}
function renderList(){
  count();
  const list=$("list");list.replaceChildren();
  const q=$("query").value.trim().toLowerCase();
  for(const b of all("[data-filter]"))b.classList.toggle("active",b.dataset.filter===filter);
  if(tab==="marks"){
    currentCue=null;
    for(const c of clip.cues){
      if(q&&![c.label,c.detail,c.layer,...(c.actions||[]).flatMap(a=>[a.label,a.quote])]
          .some(x=>x?.toLowerCase().includes(q)))continue;
      const line=el("article","entry cue");line._cue=c;line.classList.toggle("focus",cueActive(c));
      const go=()=>{seek(c.frame);if(!hasDraft(d)){selected=null;highlight();paintRange();draw();}};
      line.onclick=go;
      const top=el("div","row");
      top.append(button("跳到 "+timecode(c.frame),"pin",go,"ref",timecode(c.frame)),el("span","label",c.type));
      top.append(el("div","spacer"),button("在此处写批注","edit",()=>{
        safeChange(()=>{
          clearDraft();seek(c.frame);$("query").value="";setTab("notes");pinAnchor();
          if(c.type==="字幕")d.kind="字幕";
          if(c.layer)d.kind=c.layer;
          if(c.type==="配乐")d.kind="音乐";
          if(c.type==="音效")d.kind="音效";
          form();$("message").focus();
        });
      }));
      line.append(top,el("div","body",c.label));list.append(line);
      cueTools(c,line,top,q);
    }
    if(!list.children.length)empty(q?"没有匹配结果":"本片未附定位信息",q?"试试别的关键词":"有同版字幕或复看报告时，可在这里逐句定位。");
    return;
  }
  const items=perClip().filter(n=>(filter==="all"||n.status===filter)&&
    [n.text,n.kind,noteLabel(n.id),timecode(n.frame)].join(" ").toLowerCase().includes(q));
  if(sortByTime)items.sort(timeOrder);else items.reverse();
  if(!items.length){
    if(q||filter!=="all")empty("暂无符合条件的批注","试试切换筛选或修改关键词。");
    else empty("还没有批注","暂停在要改的地方，圈出细节，或直接写下修改意见。");
    return;
  }
  for(const n of items){
    const done=n.status==="resolved", isRange=n.b>n.a+1;
    const entry=el("article","entry"+(done?" resolved":""));
    entry.dataset.note=n.id;entry.onclick=()=>openNote(n);
    const line=el("div","row"), below=el("div","row");
    line.append(el("span","num",noteLabel(n.id)),button("回到 "+timecode(n.frame)+"（第 "+n.frame+" 帧）","pin",()=>openNote(n),"ref",
      isRange?timecode(n.a)+" – "+timecode(n.b-1):timecode(n.frame)),el("div","spacer"),el("span","label",n.kind));
    below.append(el("span","small",(isRange?"定位 "+timecode(n.frame):"")+
      (n.shapes.length?(isRange?" · ":"")+n.shapes.length+" 处圈注":"")),
      el("div","spacer"),button("回放这一段","loop",()=>openNote(n,false,true)),
      button("编辑批注","edit",()=>openNote(n,true)),button("删除批注","bin",()=>removeNote(n)),
      button(done?"重开批注":"标记为已解决",done?"undo":"done",()=>setResolved(n),"status",done?"重开":"解决"));
    const body=el("div","body",n.text||"仅圈注，待确认修改意图");
    entry.append(line,el("span","sr-only","第 "+n.frame+" 帧"),body,below);list.append(entry);
  }
  highlight();
}
function submit(){
  if(!ready || drawing || !(d.text.trim() || d.shapes.length))return;
  if(!d.edit&&notes.length>=3000){toast("批注过多，请分批处理");return;}
  pinAnchor();
  const n={id:d.edit||"N"+pad(++seq,3),clip:clip.id,frame:d.frame,a:d.a,b:d.b,
    atUs:t[d.frame],startUs:t[d.a],endUs:t[d.b],kind:d.kind,shapes:copy(d.shapes),text:d.text.trim(),status:"open"};
  const changed=d.edit;
  const i=notes.findIndex(x=>x.id===d.edit);
  if(i!==-1)notes[i]=n;else notes.push(n);
  numbers=numbering(notes);
  clearDraft();filter="all";$("query").value="";
  selected=n.id;setTab("notes");setMarks(true);seek(n.frame);drawTimeline();draw();save();
  $("message").blur();$("list").querySelector(".entry.focus")?.scrollIntoView({block:"nearest"});
  toast((changed?"已更新 ":"已添加 ")+noteLabel(n.id));
}
$("message").onfocus=()=>{v.pause();loopOff();};
$("message").oninput=()=>{
  d.text=$("message").value;
  if(d.text.trim())pinAnchor();else releaseAnchor();
  draw();position();save();
};
$("category").onchange=()=>{d.kind=$("category").value;$("categoryName").textContent=d.kind;save();};
$("add").onclick=submit;
$("clearNote").onclick=()=>safeChange(clearDraft);
$("notesTab").onclick=()=>setTab("notes");$("marksTab").onclick=()=>setTab("marks");
$("sort").onclick=()=>{sortByTime=!sortByTime;label("sort","sort",sortByTime?"按时间":"按添加");renderList();};
for(const b of all("[data-filter]"))b.onclick=()=>{filter=b.dataset.filter;renderList();};
$("search").onclick=()=>{$("finder").hidden=false;$("query").focus();};
$("query").oninput=renderList;
$("closeSearch").onclick=()=>{$("finder").hidden=true;$("query").value="";renderList();};
// 只读这一页替换前的版本。老浏览器记录只有 media、notes、drafts 和原版 ID。
const historyKey=v=>"koubo-history:"+root.scope+":"+v.id;
function previousRows(version,doc){
  check(doc,version);
  const rows=doc.notes.slice();
  let serial=Math.max(0,...rows.map(n=>Number(n.id.slice(1))));
  for(const c of version.clips){
    const x=doc.drafts?.[c.id];
    if(!x || !(x.text.trim()||x.shapes.length))continue;
    if(x.edit && rows.some(n=>n.id===x.edit && n.text===x.text && n.frame===x.frame &&
        n.a===x.a && n.b===x.b && JSON.stringify(n.shapes)===JSON.stringify(x.shapes)))continue;
    if(![x.a,x.b,x.frame].every(isInt))throw Error("缺少旧版定位");
    rows.push({id:"N"+pad(++serial,3),draft:true,clip:c.id,frame:x.frame,a:x.a,b:x.b,
      atUs:c.pts[x.frame],startUs:c.pts[x.a],endUs:c.pts[x.b],
      kind:x.kind,shapes:x.shapes,text:x.text,status:"open"});
  }
  check({...doc,notes:rows},version);
  return rows;
}
function remember(version,state){
  try{
    localStorage.setItem(historyKey(version),JSON.stringify({savedAt:version.savedAt,state}));
  }catch{toast("无法保存提醒状态，原批注仍保留");}
}
function showHistory(){
  const notice=$("historyNotice");
  notice.replaceChildren();
  for(const old of root.history||[]){
    try{
      const raw=localStorage.getItem("koubo-review:"+old.id);
      if(!raw)continue;
      const doc=JSON.parse(raw),rows=previousRows(old,doc);
      const drafts=rows.length-doc.notes.length;
      const picked=old.clips[doc.styleChoice-1];
      if((!rows.length&&!picked)||(doc.exportConfirmed&&!drafts))continue;
      const version={...old,savedAt:doc.savedAt||0};
      const flag=JSON.parse(localStorage.getItem(historyKey(version))||"null");
      const state=flag?.savedAt===version.savedAt?flag.state:null;
      if(state==="hidden")continue;
      const name="旧版 V"+old.revision;
      const text=name+" 有 "+(picked?"选款 "+picked.styleCode+" "+picked.name+(rows.length?"、":""):"")+
        (rows.length?doc.notes.length+" 条批注":"")+(drafts?"、"+drafts+" 份草稿":"")+
        (state==="saved"?"（已导出）":"待导出");
      const line=el("div","recovery");
      const send=()=>{v.pause();download(version,rows,doc.styleChoice);};
      const hide=()=>{
        ask("不再提醒 "+name+"？","本机旧批注仍会保留。隐藏后，本页不再显示这版提醒。","不再提醒",()=>{
          remember(version,"hidden");showHistory();
        });
      };
      const open=()=>{
        v.pause();
        $("historyHeading").textContent=name+" · "+old.title;
        $("historyContext").textContent="当前为 V"+root.revision+"。下方保留旧版的时码和圈注位置，返修时需按原话和画面重新定位。";
        const list=$("historyList");list.replaceChildren();
        if(picked)list.append(el("p","",old.stage==="sample"?"花字选款 "+picked.styleCode+" · "+picked.name:"解释画面选款 "+picked.styleCode+" · "+picked.name));
        const labels=numbering(rows);
        for(const n of rows.slice().sort(timeOrder)){
          const c=old.clips[n.clip-1],row=el("article","oldNote"),copy=el("div","copy");
          const time=timecode(n.frame,c)+(n.b>n.a+1?" · 区间 "+timecode(n.a,c)+" 至 "+timecode(n.b-1,c):"");
          copy.append(el("b","",noteLabel(n.id,labels)+"　"+c.name+" · "+n.kind+(n.draft?" · 未提交草稿":n.status==="resolved"?" · 已解决":"")),
            el("small","",time),el("p","",n.text||"仅圈注"));
          const sub=c.cues.find(q=>q.type==="字幕"&&q.frame<=n.frame&&q.end>n.atUs);
          if(sub)copy.append(el("small","","原字幕「"+sub.label+"」"));
          row.append(copy);
          if(n.shapes.length){
            const fig=el("figure"),[w,h]=c.size;
            const diagram=svg("svg",{viewBox:"0 0 "+w+" "+h,width:w,height:h});
            n.shapes.forEach(s=>drawShape(s,diagram,c.size));
            fig.append(diagram,el("figcaption","","原画幅圈注位置"));row.append(fig);
          }
          list.append(row);
        }
        $("exportHistory").onclick=()=>{$("historyDialog").close();send();};
        $("ignoreHistory").onclick=()=>{$("historyDialog").close();hide();};
        $("historyDialog").showModal();list.scrollTop=0;
      };
      line.append(el("strong","",text),el("span","","已保留原帧号，未移入当前版 V"+root.revision+"。"),
        button("查看旧批注",null,open,"secondary","查看旧批注"),
        button("导出旧版批注","download",send,"secondary","导出旧版"),
        button("不再提醒此版",null,hide,"link","不再提醒"));
      notice.append(line);
    }catch{
      notice.append(el("div","recovery","旧版 V"+old.revision+" 的暂存无法核对。请保留浏览器数据和已导出的批注。"));
    }
  }
  notice.hidden=!notice.childElementCount;
}
window.addEventListener("storage",e=>{
  if(root.history?.some(h=>e.key==="koubo-review:"+h.id||e.key===historyKey(h)))showHistory();
});
function download(version,rows,choice){
  const now=Date.now();
  const labels=numbering(rows);
  const data={schema:root.schema,review:version.id,revision:version.revision,stage:version.stage,
    media:version.clips.map(c=>c.sha256),notes:rows.map(n=>({...n,id:noteLabel(n.id,labels)})),
    exportedAt:new Date(now).toISOString(),title:version.title,
    clips:version.clips.map(c=>({clip:c.id,name:c.name,size:c.size,fps:c.fps,variable:c.variable,offset:c.offset,frames:c.pts.length-1})),
    units:"帧从 0 起，区间 [a,b) 含起点不含终点，frame 是圈注帧。时间单位为微秒。坐标为实际显示画面左上角至右下角的 0–1 比例。"};
  if(isSample(version))data.styleChoice=choice??null;
  try {check(data,version);}catch(err){toast(err.message);return;}
  const file=new Blob([JSON.stringify(data)],{type:"application/json;charset=utf-8"});
  if(file.size>12*1024*1024){toast("批注超过 12 MB，请减少笔划后导出");return;}
  const link=document.createElement("a");
  link.download="口播批注-"+version.id+"-"+now+".json";
  link.href=URL.createObjectURL(file);document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  $("summary").textContent=(version===root?"当前版":"旧版 V"+version.revision+"，需在新版重新定位")+"，共 "+rows.length+" 条批注。文件保留原帧号与圈注，不含视频。";
  if(choice)$("summary").textContent+=" 已选 "+version.clips[choice-1].styleCode+" 款「"+version.clips[choice-1].name+"」。";
  // A download request can be cancelled. Never mark it saved on the click alone.
  const snapshot=snapshotOf(rows,choice);
  $("saved").onclick=()=>{
    if(version===root){confirmedExport=snapshot;save();}
    else {remember(version,"saved");showHistory();}
  };
  $("filename").textContent=link.download;$("handoff").showModal();
}
$("export").onclick=()=>{
  v.pause();
  const pending=root.clips.filter(c=>hasDraft(drafts[c.id]));
  if(pending.length){
    toast("第 "+pending.map(c=>c.id).join("、")+" 条视频仍有草稿，先添加批注或取消草稿");
    if(pending[0].id!==clip.id)loadClip(pending[0].id-1);
    setTab("notes");return;
  }
  if(!notes.length&&!styleChoice){toast(sampling?"先选一款，或添加修改意见":"先在要修改的地方添加批注");return;}
  download(root,notes,styleChoice);
};
$("import").onclick=()=>{v.pause();$("file").click();};
$("file").onchange=async()=>{
  const file=$("file").files[0];$("file").value="";
  if(!file)return;
  try{
    if(file.size>12*1024*1024)throw Error("批注文件过大");
    const data=JSON.parse(await file.text());check(data);
    const apply=()=>{
      styleChoice=data.styleChoice??null;showStyles();notes=data.notes;resetSequence();drafts={};d=drafts[clip.id]=blank();clearDraft();
      $("query").value="";filter="all";drawTimeline();setTab("notes");save();toast("已导入 "+notes.length+" 条同版批注"+(styleChoice?"和选款 "+root.clips[styleChoice-1].styleCode:""));
    };
    if(styleChoice||notes.length||Object.values(drafts).some(hasDraft))
      ask("用导入的批注替换本机草稿？","文件包含 "+data.notes.length+" 条批注。当前页面的"+(sampling?"选款、":"")+"批注和未保存输入会被替换，请先导出需要保留的内容。","导入并替换",apply);
    else apply();
  }catch(err){toast(err instanceof SyntaxError?"请导入工作台导出的 JSON 批注":err.message);}
};
$("help").onclick=()=>{v.pause();$("guide").showModal();};
for(const b of all("[data-close]"))b.addEventListener("click",()=>b.closest("dialog").close());
document.addEventListener("keydown",e=>{
  if(e.isComposing||document.querySelector("dialog[open]")||!ready||drawing||dragging)return;
  stopPreview();
  const k=e.key.toLowerCase();
  if((e.metaKey||e.ctrlKey)&&k==="enter"&&tab==="notes"){e.preventDefault();submit();return;}
  if(e.target.closest("input,textarea,select,[contenteditable]")){
    if(k==="escape")e.target.blur();
    return;
  }
  if(e.ctrlKey||e.metaKey||e.altKey){
    if((e.ctrlKey||e.metaKey)&&k==="z"&&d.shapes.length){e.preventDefault();$("undo").click();}
    return;
  }
  const actions={
    " ":togglePlay,arrowleft:()=>step(e.shiftKey?-10:-1),arrowright:()=>step(e.shiftKey?10:1),
    g:jump, i:()=>bound(true),o:()=>bound(false),l:runLoop,
    n:()=>{if(document.body.classList.contains("focused"))expand();setTab("notes");$("message").focus();},
    v:()=>setMode("pointer"),c:()=>setMode("ellipse"),r:()=>setMode("rect"),
    a:()=>setMode("arrow"),p:()=>setMode("pen"),h:()=>$("hideMarks").click(),
    m:()=>$("mute").click(),f:expand,"?":()=>$("help").click(),
    escape:()=>{if(document.body.classList.contains("focused"))expand();else setMode("pointer");}
  };
  if(actions[k]){e.preventDefault();actions[k]();}
});
restore();showHistory();loadClip(which);
})();
