const root=document.documentElement, themes=["system","light","dark"], reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;

function themeLabel(){const b=document.getElementById("theme");if(b){b.textContent=root.dataset.theme==="light"?"☀":root.dataset.theme==="dark"?"☾":"◐";b.setAttribute("aria-label","Appearance: "+root.dataset.theme+". Change appearance")}const dark=root.dataset.theme==="dark"||(root.dataset.theme==="system"&&matchMedia("(prefers-color-scheme:dark)").matches);document.querySelector('meta[name=theme-color]')?.setAttribute("content",dark?"#151e29":"#f4f7fa")}
themeLabel();document.getElementById("theme")?.addEventListener("click",()=>{root.dataset.theme=themes[(themes.indexOf(root.dataset.theme)+1)%themes.length];try{localStorage.setItem("jl-theme",root.dataset.theme);document.cookie="jl_theme="+root.dataset.theme+"; Path=/; Max-Age=31536000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"")}catch{}themeLabel()});
window.addEventListener("storage",e=>{if(e.key==="jl-theme"&&themes.includes(e.newValue)){root.dataset.theme=e.newValue;themeLabel()}});matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change",themeLabel);
document.getElementById("copy-code")?.addEventListener("click",async()=>{const status=document.getElementById("copy-status");try{await navigator.clipboard.writeText(document.getElementById("activation-code").textContent);status.textContent="Copied."}catch{status.textContent="Select the code and copy manually."}});
const loading=document.getElementById("loading"),back=document.getElementById("back-trail").getContext("2d"),front=document.getElementById("front-trail").getContext("2d");
let frame=0,history=[],last=0,angle=0,tilt=-.6,loadTimer=0;
function orbit(t){
 if(loading.hidden)return;
 const dt=last?Math.min((t-last)/1000,.045):.016;last=t;
 const velocity=3.3+1.45*Math.sin(angle+.4);angle+=velocity*dt;tilt+=dt*.62;
 const u=105*Math.cos(angle),v=30*Math.sin(angle),p={x:140+u*Math.cos(tilt)-v*Math.sin(tilt),y:115+u*Math.sin(tilt)+v*Math.cos(tilt),z:Math.sin(angle),t};
 history.push(p);history=history.filter(q=>t-q.t<820);
 for(const [c,isFront] of [[back,false],[front,true]]){
 c.clearRect(0,0,280,230);c.lineCap="round";c.lineJoin="round";
 for(let i=1;i<history.length;i++){const a=history[i-1],b=history[i];if((a.z>=0)!==isFront||(b.z>=0)!==isFront)continue;const f=Math.max(0,1-(t-b.t)/820);c.beginPath();c.moveTo(a.x,a.y);c.lineTo(b.x,b.y);
 for(const [rgb,width,opacity] of [["30,102,180",13,.28],["51,167,223",8,.73],["154,225,248",3,.92]]){c.strokeStyle="rgba("+rgb+","+f*f*opacity+")";c.lineWidth=.5+f*width;c.stroke()}}
 if((p.z>=0)===isFront){c.fillStyle="#58a8df";c.beginPath();c.arc(p.x,p.y,5.5+p.z*.7,0,Math.PI*2);c.fill()}
 }frame=requestAnimationFrame(orbit);
}
function showLoader(){if(!loading.hidden)return;loading.hidden=false;history=[];last=0;angle=.2;tilt=-.6;if(!reduced)frame=requestAnimationFrame(orbit)}
function hideLoader(){clearTimeout(loadTimer);cancelAnimationFrame(frame);loading.hidden=true}
function deferLoader(){clearTimeout(loadTimer);loadTimer=setTimeout(showLoader,140)}
window.addEventListener("pageshow",()=>{hideLoader();document.querySelectorAll("[aria-busy=true]").forEach(e=>e.removeAttribute("aria-busy"));document.querySelectorAll("form[data-pending]").forEach(f=>delete f.dataset.pending)});
const sheet=document.getElementById("confirm-sheet");let confirmResolve=null;
function ask(message){if(!sheet?.showModal)return Promise.resolve(window.confirm(message));document.getElementById("confirm-message").textContent=message;sheet.showModal();return new Promise(r=>confirmResolve=r)}
document.getElementById("confirm-cancel")?.addEventListener("click",()=>sheet.close("cancel"));
document.getElementById("confirm-accept")?.addEventListener("click",()=>sheet.close("accept"));
sheet?.addEventListener("close",()=>{const r=confirmResolve;confirmResolve=null;r?.(sheet.returnValue==="accept")});
function initForms(scope=document){
 for(const form of scope.querySelectorAll("form")){
 if(form.dataset.bound)continue;form.dataset.bound="1";
 form.addEventListener("submit",async event=>{
  if(form.dataset.native==="1"){delete form.dataset.native;return}
  if(form.dataset.pending){event.preventDefault();return}
  const submitter=event.submitter;
  if(form.id==="rate-form"||form.dataset.practice==="1"){event.preventDefault();await practiceSubmit(form,submitter);return}
  const msg=form.dataset.confirm||submitter?.dataset.submitConfirm;
  const isAuth=document.body.classList.contains("page-login")||document.body.classList.contains("page-activate");
  if(!msg&&!isAuth){form.dataset.pending="1";submitter?.setAttribute("aria-busy","true");deferLoader();return}
  event.preventDefault();form.dataset.pending="1";
  if(msg&&!await ask(msg)){delete form.dataset.pending;return}
  submitter?.setAttribute("aria-busy","true");
  if(isAuth){showLoader();if(!reduced)await new Promise(r=>setTimeout(r,520))}else deferLoader();
  form.dataset.native="1";form.requestSubmit(submitter||undefined);
 });
 }
}
let practiceBusy=false;
async function practiceSubmit(form,submitter){
 if(practiceBusy)return;practiceBusy=true;const card=document.getElementById("practice-card"),data=new FormData(form);
 if(submitter?.name)data.set(submitter.name,submitter.value);
 const known=data.get("known");
 if(card&&known!==null){card.classList.remove("dragging");card.dataset.swipe=known==="1"?"yes":"no";card.classList.add(known==="1"?"fly-right":"fly-left");if(!reduced)await new Promise(r=>setTimeout(r,200))}
 try{
 const r=await fetch(form.action||location.href,{method:"POST",body:data,credentials:"same-origin",headers:{"Accept":"text/html"}});
 if(!r.ok){location.assign(r.url||location.href);return}
 const doc=new DOMParser().parseFromString(await r.text(),"text/html"),next=doc.querySelector("main");
 if(!next||!doc.body.classList.contains("view-session")){location.assign(r.url||location.href);return}
 document.querySelector("main").replaceWith(next);document.body.className=doc.body.className;window.history.replaceState(null,"",r.url);
 initForms(next);initFlashcard();window.scrollTo({top:0,behavior:"instant"});
 }catch{card?.classList.remove("fly-left","fly-right");alert("Connection interrupted. Your saved answers are safe; refresh to resume.")}
 finally{practiceBusy=false}
}
function initFlashcard(){
 const card=document.getElementById("practice-card");if(!card)return;
 let x=0,y=0,drag=false,ignore=false;
 const flip=()=>{const on=card.classList.toggle("flipped");card.setAttribute("aria-pressed",String(on));document.getElementById("card-front")?.setAttribute("aria-hidden",String(on));document.getElementById("card-back")?.setAttribute("aria-hidden",String(!on))};
 const reset=()=>{card.classList.remove("dragging");card.style.setProperty("--drag-x","0px");card.style.setProperty("--drag-rot","0deg");delete card.dataset.swipe};
 card.addEventListener("click",()=>{if(!ignore&&!practiceBusy)flip();ignore=false});
 card.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();flip()}else if(e.key==="ArrowLeft"||e.key==="ArrowRight"){e.preventDefault();document.getElementById("rate-form").requestSubmit(document.getElementById(e.key==="ArrowRight"?"known":"not-known"))}});
 card.addEventListener("pointerdown",e=>{if(practiceBusy)return;x=e.clientX;y=e.clientY;drag=true;ignore=false;card.setPointerCapture(e.pointerId);card.classList.add("dragging")});
 card.addEventListener("pointermove",e=>{if(!drag)return;const dx=e.clientX-x,dy=e.clientY-y;if(Math.abs(dx)>Math.abs(dy)*1.2){card.style.setProperty("--drag-x",dx+"px");card.style.setProperty("--drag-rot",Math.max(-16,Math.min(16,dx/12))+"deg");if(Math.abs(dx)>35)card.dataset.swipe=dx>0?"yes":"no";else delete card.dataset.swipe}});
 card.addEventListener("pointerup",e=>{if(!drag)return;drag=false;const dx=e.clientX-x,dy=e.clientY-y;if(Math.abs(dx)>65&&Math.abs(dx)>Math.abs(dy)*1.5){ignore=true;document.getElementById("rate-form").requestSubmit(document.getElementById(dx>0?"known":"not-known"))}else{ignore=Math.abs(dx)>12;reset()}});
 card.addEventListener("pointercancel",()=>{drag=false;reset()});
 const shuffle=card.closest("main").querySelector('form[action$="/shuffle"]');if(shuffle)shuffle.dataset.practice="1";
}
initForms();initFlashcard();
document.querySelectorAll("[data-auto-submit]").forEach(e=>e.addEventListener("change",()=>e.form.requestSubmit()));
document.querySelectorAll(".category-chip").forEach(b=>b.addEventListener("click",()=>{const filter=b.dataset.shopFilter;document.querySelectorAll(".category-chip").forEach(x=>{const active=x===b;x.classList.toggle("selected",active);x.setAttribute("aria-pressed",String(active))});let count=0;document.querySelectorAll(".shop-item").forEach(x=>{const show=filter==="All"||(filter==="Owned"?x.dataset.owned==="1":x.dataset.category===filter);x.hidden=!show;if(show)count++});const empty=document.getElementById("empty-shop");if(empty)empty.hidden=!!count}));
const clock=document.getElementById("exam-clock");if(clock){const end=Number(clock.dataset.deadline),start=Number(clock.dataset.serverNow),base=performance.now();let expired=false;function tick(){const left=Math.max(0,Math.ceil(end-start-(performance.now()-base)/1000));clock.textContent="Time left: "+Math.floor(left/60)+":"+String(left%60).padStart(2,"0");if(left===0&&!expired){expired=true;document.getElementById("exam-form").requestSubmit()}}tick();setInterval(tick,250)}
if("serviceWorker" in navigator&&window.isSecureContext)navigator.serviceWorker.register("/service-worker.js").catch(()=>{});


/* Parent routes, rather than an unreliable POST/redirect browser history. */
for(const b of document.querySelectorAll("[data-back]")){
 const parent=[...document.querySelectorAll("main a")].find(a=>a.classList.contains("parent-link")||a.textContent.trim().startsWith("‹"));
 if(parent)b.href=parent.href;
 else {const body=document.body;const path=location.pathname;
 if(body.classList.contains("view-shop")||body.classList.contains("view-customize")){const chibi=[...document.querySelectorAll(".dock a")].find(a=>a.textContent.trim()==="Chibi");if(chibi)b.href=chibi.href}
 else if(body.classList.contains("view-result")||body.classList.contains("view-take")){const link=document.querySelector('main a[href*="/exams/"]');b.href=link?.href||"/learn/assessments"}
 else if(path.startsWith("/learn/"))b.href="/learn/";
 }
}
for(const b of document.querySelectorAll("[data-open-details]"))b.addEventListener("click",()=>{const d=document.getElementById(b.dataset.openDetails);if(d){d.open=true;d.querySelector("input:not([type=hidden])")?.focus()}});
let personRole="student";
function filterPeople(){const q=(document.getElementById("people-search")?.value||"").trim().toLowerCase(),status=document.getElementById("people-status")?.value||"all";let count=0;for(const r of document.querySelectorAll(".directory-row")){const show=r.dataset.role===personRole&&(status==="all"||r.dataset.status===status)&&r.dataset.search.includes(q);r.hidden=!show;if(show)count++}const empty=document.getElementById("people-empty");if(empty)empty.hidden=count>0}
document.querySelectorAll("[data-person-role]").forEach(b=>b.addEventListener("click",()=>{personRole=b.dataset.personRole;document.querySelectorAll("[data-person-role]").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));filterPeople()}));
document.getElementById("people-search")?.addEventListener("input",filterPeople);document.getElementById("people-status")?.addEventListener("change",filterPeople);
document.addEventListener("click",e=>{for(const d of document.querySelectorAll(".overflow-menu[open]"))if(!d.contains(e.target))d.open=false});
const category=document.getElementById("shop-category"),ownedOnly=document.getElementById("shop-owned");function filterShop(){let count=0;for(const item of document.querySelectorAll(".shop-item")){const show=(!category||category.value==="All"||item.dataset.category===category.value)&&(!ownedOnly?.checked||item.dataset.owned==="1");item.hidden=!show;if(show)count++}const empty=document.getElementById("empty-shop");if(empty)empty.hidden=!!count;const countLabel=document.getElementById("collection-count");if(countLabel)countLabel.textContent=count+" items"}
category?.addEventListener("change",filterShop);ownedOnly?.addEventListener("change",filterShop);

let shopTab="All";
for(const button of document.querySelectorAll("[data-shop-tab]"))button.addEventListener("click",()=>{
 shopTab=button.dataset.shopTab;
 for(const b of document.querySelectorAll("[data-shop-tab]"))b.setAttribute("aria-pressed",String(b===button));
 let count=0;
 for(const item of document.querySelectorAll(".shop-item")){item.hidden=shopTab!=="All"&&item.dataset.category!==shopTab;if(!item.hidden)count++}
 const empty=document.getElementById("empty-shop");if(empty)empty.hidden=count!==0;
 const label=document.getElementById("collection-count");if(label)label.textContent=count+" items";
});
