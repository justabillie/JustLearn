const root=document.documentElement, themes=["system","light","dark"], reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;

function syncActionLabels(shown){
 if(shown)root.dataset.actionLabels="shown";else delete root.dataset.actionLabels;
 document.querySelectorAll("[data-show-action-labels]").forEach(input=>input.checked=shown);
}
try{syncActionLabels(localStorage.getItem("jl-action-labels")==="shown")}catch{}
document.addEventListener("change",e=>{
 if(!e.target.matches?.("[data-show-action-labels]"))return;
 syncActionLabels(e.target.checked);
 try{localStorage.setItem("jl-action-labels",e.target.checked?"shown":"hidden")}catch{}
});
window.addEventListener("storage",e=>{if(e.key==="jl-action-labels")syncActionLabels(e.newValue==="shown")});

function isDark(){return root.dataset.theme==="dark"||(root.dataset.theme==="system"&&matchMedia("(prefers-color-scheme:dark)").matches)}
function themeLabel(){const b=document.getElementById("theme");if(b){b.textContent=isDark()?"☀":"☾";b.setAttribute("aria-label",isDark()?"Switch to light mode":"Switch to dark mode")}document.querySelector('meta[name=theme-color]')?.setAttribute("content",isDark()?"#151e29":"#f4f7fa");const v=document.getElementById("appearance-value");if(v)v.textContent=root.dataset.theme;document.querySelectorAll("[data-theme-choice]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.themeChoice===root.dataset.theme)))}
function setTheme(mode){root.dataset.theme=mode;try{localStorage.setItem("jl-theme",mode);document.cookie="jl_theme="+mode+"; Path=/; Max-Age=31536000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"")}catch{}themeLabel()}
themeLabel();document.getElementById("theme")?.addEventListener("click",()=>setTheme(isDark()?"light":"dark"));
document.addEventListener("click",e=>{const b=e.target.closest?.("[data-theme-choice]");if(b)setTheme(b.dataset.themeChoice)});
window.addEventListener("storage",e=>{if(e.key==="jl-theme"&&themes.includes(e.newValue)){root.dataset.theme=e.newValue;themeLabel()}});matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change",themeLabel);
function initCopyCode(){
 const button=document.getElementById("copy-code");
 if(!button||button.dataset.bound)return;
 button.dataset.bound="1";
 const original=button.textContent.trim()||"Copy code";
 let resetTimer=0;
 button.addEventListener("click",async()=>{
  clearTimeout(resetTimer);
  const code=document.getElementById("activation-code")?.textContent.trim();
  if(!code)return;
  try{
   if(!navigator.clipboard?.writeText)throw Error("Clipboard unavailable");
   await navigator.clipboard.writeText(code);
   button.textContent="Copied";
   button.setAttribute("aria-label","Code copied");
  }catch{
   button.textContent="Copy failed";
   button.setAttribute("aria-label","Copy failed. Select the code manually.");
  }
  resetTimer=setTimeout(()=>{button.textContent=original;button.removeAttribute("aria-label")},1500);
 });
}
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
 if(form.matches("[data-inline-form]")){
  form.addEventListener("submit",event=>{event.preventDefault();submitInline(form,event.submitter)});
  continue;
 }
 form.addEventListener("submit",async event=>{
  if(form.dataset.native==="1"){delete form.dataset.native;return}
  if(form.dataset.pending){event.preventDefault();return}
  const submitter=event.submitter;
  if(navController&&form.method.toLowerCase()!=="get"){++navGeneration;navController.abort();navController=null;root.classList.remove("jl-navigating")}
  if(form.method.toLowerCase()==="get"&&canSoftNavigate()&&!form.target){
   const url=new URL(form.action||location.href,location.href);
   if(url.origin===location.origin){event.preventDefault();const data=new FormData(form);if(submitter?.name)data.append(submitter.name,submitter.value);url.search=new URLSearchParams(data).toString();softNavigate(url.href);return}
  }
  if(form.id==="rate-form"||form.dataset.practice==="1"){event.preventDefault();await practiceSubmit(form,submitter);return}
  const msg=form.dataset.confirm||submitter?.dataset.submitConfirm;
  const isAuth=document.body.classList.contains("page-login")||document.body.classList.contains("page-activate");
  if(!msg&&!isAuth){
   if(new URL(form.getAttribute("action")||location.href,location.href).pathname==="/logout")await window.jlClearOffline?.();
   if(form.method.toLowerCase()==="post")invalidatePages(true);form.dataset.pending="1";submitter?.setAttribute("aria-busy","true");deferLoader();return}
  event.preventDefault();form.dataset.pending="1";
  if(msg&&!await ask(msg)){delete form.dataset.pending;return}
  if(new URL(form.getAttribute("action")||location.href,location.href).pathname==="/logout")await window.jlClearOffline?.();
  submitter?.setAttribute("aria-busy","true");
  invalidatePages(true);deferLoader();
  // Leave the original submit event before requesting a native submission.
  setTimeout(()=>{if(!form.isConnected)return;form.dataset.native="1";form.requestSubmit(submitter||undefined)},0);
 });
 }
}
// Save compact editors without leaving their parent page.
async function submitInline(form,submitter){
 if(form.dataset.pending)return;
 if(form.dataset.confirm&&!await ask(form.dataset.confirm))return;
 if(form.dataset.pending)return;
 form.dataset.pending="1";
 const data=new FormData(form);
 if(submitter?.name)data.append(submitter.name,submitter.value);
 if(submitter)submitter.disabled=true;
 ++navGeneration;navController?.abort();navController=null;
 root.classList.remove("jl-navigating");invalidatePages(true);
 const showError=message=>{
  let alert=form.querySelector("[data-inline-error]");
  if(!alert){alert=document.createElement("p");alert.dataset.inlineError="1";alert.setAttribute("role","alert");form.append(alert)}
  alert.textContent=message;
 };
 try{
  const response=await fetch(form.action,{method:"POST",body:data,credentials:"same-origin",headers:{Accept:"text/html"}});
  if(!response.ok||!response.headers.get("content-type")?.includes("text/html"))throw Error();
  const doc=new DOMParser().parseFromString(await response.text(),"text/html");
  const page=capturePage(doc),old=document.querySelector("main");
  if(!validPage(page)||!old){location.assign(response.url||location.href);return}
  if(!form.isConnected)return;
  const target=new URL(response.url||location.href,location.href);
  const same=target.href===location.href,scroll=window.scrollY;
  if(!same){saveScroll();history.pushState({jlNav:navSession,jlScroll:0},"",target.href)}
  document.body.className=page.bodyClass;document.title=page.title;
  updateShell(page,{cached:false});page.main.classList.add("jl-fast-page");
  old.replaceWith(page.main);renderedUrl=location.href;initPage();
  window.scrollTo(0,same?scroll:0);scheduleWarm();
 }catch{
  showError("Could not confirm the save. Check your connection and refresh to verify before trying again.");
 }finally{
  delete form.dataset.pending;if(submitter)submitter.disabled=false;
 }
}
let practiceBusy=false;
const cardCache=new Map();
let cardPrefetchTimer=0;
function clearCardCache(){
 clearTimeout(cardPrefetchTimer);
 for(const entry of cardCache.values())entry.controller.abort();
 cardCache.clear();
}
function cardDocument(url,entry){
 return fetch(url,{credentials:"same-origin",cache:"no-store",signal:entry.controller.signal,headers:{"Accept":"text/html","X-JustLearn-Card":"1"}}).then(async r=>{
  if(!r.ok||new URL(r.url).origin!==location.origin)throw Error("Card unavailable");
  return {doc:new DOMParser().parseFromString(await r.text(),"text/html"),url:r.url};
 });
}
function cachedCard(url){
 const old=cardCache.get(url);
 if(old&&Date.now()-old.at<12000)return old;
 old?.controller.abort();
 const entry={at:Date.now(),controller:new AbortController()};
 entry.promise=cardDocument(url,entry);entry.promise.catch(()=>{if(cardCache.get(url)===entry)cardCache.delete(url)});
 cardCache.set(url,entry);return entry;
}
function prefetchCards(){
 clearTimeout(cardPrefetchTimer);
 cardPrefetchTimer=setTimeout(()=>{
  if(practiceBusy||document.hidden||navController)return;
  const urls=[...document.querySelectorAll("a.card-nav")].map(a=>a.href);
  for(const [url,e] of cardCache)if(!urls.includes(url)){e.controller.abort();cardCache.delete(url)}
  for(const url of urls)cachedCard(url);
 },100);
}
function replaceCardPage(doc,url,direction="next",updateHeader=false){
 const student=document.body.classList.contains("view-session");
 const selector=student?"main":"[data-card-browser]";
 const next=doc.querySelector(selector),old=document.querySelector(selector);
 if(!next||!old||!doc.body.classList.contains(student?"view-session":"view-deck"))return false;
 // Preserve teacher editors and page scroll; the student's progress, toolbar
 // and rating controls are refreshed from the authoritative server response.
 const scroll=window.scrollY;
 old.replaceWith(next);
 document.body.className=doc.body.className;
 window.history.replaceState(window.history.state,"",url);renderedUrl=location.href;
 if(updateHeader){
  const bell=doc.querySelector(".header-tools .bell"),existing=document.querySelector(".header-tools .bell");
  if(bell&&existing)existing.replaceWith(bell);
 }
 if(!reduced){
  const stage=next.querySelector(".flashcard-deck")||next;
  stage.animate([{opacity:.45,transform:"translateX("+(direction==="prev"?-12:12)+"px)"},{opacity:1,transform:"translateX(0)"}],{duration:190,easing:"ease-out"});
 }
 initForms(next);initFlashcard();initAutoSubmit(next);themeSelects(next);
 window.scrollTo({top:scroll,behavior:"instant"});
 return true;
}
async function navigateCard(link){
 if(practiceBusy||navController)return;
 practiceBusy=true;
 const entry=cachedCard(link.href),direction=link.classList.contains("prev")?"prev":"next";
 link.setAttribute("aria-busy","true");document.querySelector(".card-stage")?.setAttribute("aria-busy","true");
 try{
  const result=await entry.promise;
  if(!replaceCardPage(result.doc,result.url,direction)){
   location.assign(result.url);return;
  }
  clearCardCache();
 }catch{
  clearCardCache();
  link.removeAttribute("aria-busy");
  document.querySelector(".card-stage")?.removeAttribute("aria-busy");
  const hint=document.querySelector(".card-hint");if(hint)hint.textContent="Connection interrupted. Tap the arrow to retry.";
 }finally{practiceBusy=false;prefetchCards()}
}
document.addEventListener("click",e=>{
 const a=e.target.closest?.("a.card-nav");
 if(!a||e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
 e.preventDefault();navigateCard(a);
});
window.addEventListener("pagehide",clearCardCache);
document.addEventListener("visibilitychange",()=>{if(document.hidden)clearCardCache();else prefetchCards()});
async function practiceSubmit(form,submitter){
 if(practiceBusy||navController)return;practiceBusy=true;invalidatePages(true);clearCardCache();const card=document.getElementById("practice-card"),data=new FormData(form);
 if(submitter?.name)data.set(submitter.name,submitter.value);
 const known=data.get("known");
 if(card&&known!==null){card.classList.remove("dragging");card.dataset.swipe=known==="1"?"yes":"no";card.classList.add(known==="1"?"fly-right":"fly-left")}
 try{
 const r=await fetch(form.action||location.href,{method:"POST",body:data,credentials:"same-origin",headers:{"Accept":"text/html"}});
 if(!r.ok){location.assign(r.url||location.href);return}
 const doc=new DOMParser().parseFromString(await r.text(),"text/html"),next=doc.querySelector("main");
 if(!next||!doc.body.classList.contains("view-session")){location.assign(r.url||location.href);return}
 if(!replaceCardPage(doc,r.url,"next",true)){location.assign(r.url);return}
 }catch{card?.classList.remove("fly-left","fly-right");alert("Connection interrupted. Your saved answers are safe; refresh to resume.")}
 finally{practiceBusy=false;prefetchCards()}
}
function initFlashcard(){
 const card=document.getElementById("practice-card");if(!card||card.dataset.bound)return;card.dataset.bound="1";
 let x=0,y=0,drag=false,ignore=false;
 const flip=()=>{const on=card.classList.toggle("flipped");card.setAttribute("aria-pressed",String(on));document.getElementById("card-front")?.setAttribute("aria-hidden",String(on));document.getElementById("card-back")?.setAttribute("aria-hidden",String(!on))};
 const reset=()=>{card.classList.remove("dragging");card.style.setProperty("--drag-x","0px");card.style.setProperty("--drag-rot","0deg");delete card.dataset.swipe};
 card.addEventListener("click",()=>{if(!ignore&&!practiceBusy)flip();ignore=false});
 card.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();flip()}else if(e.key==="ArrowLeft"||e.key==="ArrowRight"){e.preventDefault();const link=document.querySelector(e.key==="ArrowRight"?"a.card-nav.next":"a.card-nav.prev");if(link)navigateCard(link)}});
 card.addEventListener("pointerdown",e=>{if(practiceBusy||!document.getElementById("rate-form"))return;x=e.clientX;y=e.clientY;drag=true;ignore=false;card.setPointerCapture(e.pointerId);card.classList.add("dragging")});
 card.addEventListener("pointermove",e=>{if(!drag)return;const dx=e.clientX-x,dy=e.clientY-y;if(Math.abs(dx)>Math.abs(dy)*1.2){card.style.setProperty("--drag-x",dx+"px");card.style.setProperty("--drag-rot",Math.max(-16,Math.min(16,dx/12))+"deg");if(Math.abs(dx)>35)card.dataset.swipe=dx>0?"yes":"no";else delete card.dataset.swipe}});
 card.addEventListener("pointerup",e=>{if(!drag)return;drag=false;const dx=e.clientX-x,dy=e.clientY-y;if(Math.abs(dx)>65&&Math.abs(dx)>Math.abs(dy)*1.5){ignore=true;document.getElementById("rate-form").requestSubmit(document.getElementById(dx>0?"known":"not-known"))}else{ignore=Math.abs(dx)>12;reset()}});
 card.addEventListener("pointercancel",()=>{drag=false;reset()});
 const shuffle=card.closest("main").querySelector('form[action$="/shuffle"]');if(shuffle)shuffle.dataset.practice="1";
 const filter=card.closest("main").querySelector(".card-filter");if(filter)filter.dataset.practice="1";
}
function initAutoSubmit(scope=document){scope.querySelectorAll("[data-auto-submit]").forEach(e=>e.addEventListener("change",()=>e.form.requestSubmit()))}
let examTimer=0;
function initExamClock(){clearInterval(examTimer);examTimer=0;const clock=document.getElementById("exam-clock");if(clock){const end=Number(clock.dataset.deadline),start=Number(clock.dataset.serverNow),base=performance.now();let expired=false;function tick(){const left=Math.max(0,Math.ceil(end-start-(performance.now()-base)/1000));clock.textContent="Time left: "+Math.floor(left/60)+":"+String(left%60).padStart(2,"0");if(left===0&&!expired){expired=true;document.getElementById("exam-form").requestSubmit()}}tick();if(!expired)examTimer=setInterval(()=>{if(!clock.isConnected||expired){clearInterval(examTimer);examTimer=0;return}tick()},250)}}
if("serviceWorker" in navigator&&window.isSecureContext)navigator.serviceWorker.register("/service-worker.js",{updateViaCache:"none"}).catch(()=>{});


function initDetails(){for(const b of document.querySelectorAll("[data-open-details]"))b.addEventListener("click",()=>{const d=document.getElementById(b.dataset.openDetails);if(d){d.open=true;d.querySelector("input:not([type=hidden])")?.focus()}})}
let personRole="student";
function updateInviteStatuses(){
 for(const row of document.querySelectorAll(".directory-row[data-status=pending]")){
  const expires=Number(row.dataset.expires);
  if(expires&&expires<=Date.now()/1000){row.dataset.status="expired";const label=row.querySelector("[data-status-label]");if(label)label.textContent="Expired"}
 }
}
let inviteExpiryTimer=0;
function scheduleInviteExpiry(){
 clearTimeout(inviteExpiryTimer);updateInviteStatuses();
 const times=[...document.querySelectorAll(".directory-row[data-status=pending]")].map(r=>Number(r.dataset.expires)*1000).filter(t=>t>Date.now());
 if(times.length)inviteExpiryTimer=setTimeout(()=>{updateInviteStatuses();filterPeople();scheduleInviteExpiry()},Math.min(2147483647,Math.max(50,Math.min(...times)-Date.now()+50)));
}
function filterPeople(){updateInviteStatuses();const q=(document.getElementById("people-search")?.value||"").trim().toLowerCase(),status=document.getElementById("people-status")?.value||"all";let count=0;for(const r of document.querySelectorAll(".directory-row")){const show=r.dataset.role===personRole&&(status==="all"||r.dataset.status===status)&&r.dataset.search.includes(q);r.hidden=!show;if(show)count++}const empty=document.getElementById("people-empty");if(empty)empty.hidden=count>0}
function initPeople(){personRole="student";scheduleInviteExpiry();document.querySelectorAll("[data-person-role]").forEach(b=>b.addEventListener("click",()=>{personRole=b.dataset.personRole;document.querySelectorAll("[data-person-role]").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));filterPeople()}));
document.getElementById("people-search")?.addEventListener("input",filterPeople);document.getElementById("people-status")?.addEventListener("change",filterPeople)}
document.addEventListener("click",e=>{for(const d of document.querySelectorAll(".overflow-menu[open]"))if(!d.contains(e.target))d.open=false});

function liveCredentials(){
 const username=document.querySelector("[data-username-check]"),status=document.getElementById("username-status");
 if(username&&status){let timer=0,seq=0;const check=()=>{clearTimeout(timer);const n=++seq,v=username.value.trim(),form=username.form;username.setCustomValidity("");
 if(!v){status.textContent="";return}if(!/^[a-zA-Z0-9_.-]{3,32}$/.test(v)){status.textContent="Use 3–32 letters, numbers, dots, underscores or hyphens.";return}
 timer=setTimeout(async()=>{try{const data=new FormData();data.set("csrf",form.elements.csrf.value);data.set("username",v);data.set("code",form.elements.code?.value||"");const r=await fetch(username.dataset.checkUrl,{method:"POST",body:data,credentials:"same-origin"});if(n!==seq)return;if(!r.ok){status.textContent="Availability will be checked on submission.";return}const x=await r.json();if(n!==seq)return;status.textContent=x.status==="taken"?"Username already taken":x.status==="available"?"Username available":"Enter your activation code to check availability.";username.setCustomValidity(x.status==="taken"?"Username already taken":"");}catch{if(n===seq)status.textContent="Availability will be checked on submission."}},500)};
 username.addEventListener("input",check);username.form.elements.code?.addEventListener("input",check)}
 for(const field of document.querySelectorAll('input[name="password"][autocomplete="new-password"]')){
 const form=field.form,confirm=form.elements.confirm;let hint=form.querySelector("#password-status");
 if(!hint){hint=document.createElement("small");hint.setAttribute("role","status");field.closest("label").after(hint)}
 const update=()=>{const v=field.value;hint.textContent=v.length<8?"At least 8 characters required ("+v.length+"/8)":v.length>=12&&/[A-Z]/.test(v)&&/[a-z]/.test(v)&&/[0-9]/.test(v)?"Looks stronger":"Valid length. A longer, unique password is recommended.";if(confirm)confirm.setCustomValidity(confirm.value&&confirm.value!==v?"Passwords do not match":"")};
 field.addEventListener("input",update);confirm?.addEventListener("input",update);
 }
}

/* Progressive themed single-selects: retain original field for form submission. */
function themeSelects(scope=document){
 for(const s of scope.querySelectorAll("select:not([multiple])")){
  if(s.dataset.themed||s.size>1)continue;s.dataset.themed="1";
  const wrap=document.createElement("div"),button=document.createElement("button"),list=document.createElement("div");
  wrap.className="themed-select";button.className="select-trigger";button.type="button";button.setAttribute("aria-haspopup","listbox");button.setAttribute("aria-expanded","false");button.disabled=s.disabled;
  list.className="select-menu";list.hidden=true;list.setAttribute("role","listbox");
  const label=s.closest("label");button.setAttribute("aria-label",s.getAttribute("aria-label")||label?.textContent.trim().split("\n")[0]||s.name.replaceAll("_"," "));
  s.after(wrap);wrap.append(button,list);s.hidden=true;
  const sync=()=>{button.textContent=s.selectedOptions[0]?.textContent||"Choose";for(const [i,b] of [...list.children].entries())b.setAttribute("aria-selected",String(i===s.selectedIndex))};
  const close=()=>{list.hidden=true;button.setAttribute("aria-expanded","false")};
  const open=()=>{for(const w of document.querySelectorAll(".select-menu:not([hidden])")){w.hidden=true;w.previousElementSibling.setAttribute("aria-expanded","false")}list.hidden=false;button.setAttribute("aria-expanded","true");(list.children[s.selectedIndex]||list.querySelector("button:not(:disabled)"))?.focus()};
  for(const [i,o] of [...s.options].entries()){
   const b=document.createElement("button");b.type="button";b.setAttribute("role","option");b.textContent=o.textContent;b.disabled=o.disabled;
   b.addEventListener("click",()=>{s.selectedIndex=i;sync();close();button.focus();s.dispatchEvent(new Event("change",{bubbles:true}))});list.append(b);
  }
  button.addEventListener("click",()=>list.hidden?open():close());
  wrap.addEventListener("keydown",e=>{if(e.key==="Escape"){close();button.focus();e.preventDefault()}else if(e.key==="Tab"){close()}else if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();if(list.hidden)open();else {const opts=[...list.querySelectorAll("button:not(:disabled)")],i=opts.indexOf(document.activeElement);opts[(i+(e.key==="ArrowDown"?1:-1)+opts.length)%opts.length]?.focus()}}});
  s.addEventListener("change",sync);s.addEventListener("invalid",()=>button.focus());sync();
 }
}
document.addEventListener("pointerdown",e=>{for(const list of document.querySelectorAll(".select-menu:not([hidden])"))if(!list.parentElement.contains(e.target)){list.hidden=true;list.previousElementSibling.setAttribute("aria-expanded","false")}});

function initPhoneAlerts(){const phone=document.getElementById("phone-alerts");
if(phone){
 const status=document.getElementById("push-status");
 const postPush=async(path,sub)=>{invalidatePages(true);const data=new FormData();data.set("csrf",document.querySelector("input[name=csrf]").value);if(sub)data.set("subscription",JSON.stringify(sub));const r=await fetch("/push/"+path,{method:"POST",body:data,credentials:"same-origin"});if(!r.ok)throw Error("Push request failed");return r.json()};
 phone.addEventListener("click",async e=>{const action=e.target.closest("[data-push]")?.dataset.push;if(!action)return;
 if(!window.isSecureContext||!("serviceWorker" in navigator)||!("PushManager" in window)||!("Notification" in window)){status.textContent="Use HTTPS and install JustLearn on the Home Screen on iOS.";return}
 try{if(action==="enable"){
 const permission=await Notification.requestPermission();if(permission!=="granted"){status.textContent="Notifications were not allowed. Check device settings.";return}
 const reg=await navigator.serviceWorker.ready;let sub=await reg.pushManager.getSubscription();
 if(!sub){const raw=phone.dataset.key.replace(/-/g,"+").replace(/_/g,"/");const key=Uint8Array.from(atob(raw+"=".repeat((4-raw.length%4)%4)),c=>c.charCodeAt(0));sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key})}
 await postPush("subscribe",sub);status.textContent="Enabled on this device. Add a study reminder below.";
 }else if(action==="test"){await postPush("test");status.textContent="Test sent. Check your device notifications."}
 else {await postPush("disable");const reg=await navigator.serviceWorker.ready;const sub=await reg.pushManager.getSubscription();if(sub)await sub.unsubscribe();status.textContent="Phone alerts disabled."}
 }catch{status.textContent="Could not complete the request. Check permissions and server setup."}});
}

}

/* Profile image adjustment: same drag / pinch / rotation model as 4Tunes. */
function initPhoto(){const d=document.getElementById("photo-dialog");if(!d)return;
const $=id=>document.getElementById(id),canvas=$("photo-canvas"),ctx=canvas.getContext("2d"),size=320,stage=d.querySelector(".photo-stage"),tools=d.querySelector(".photo-tools"),file=$("profile-photo-file"),status=$("photo-status"),points=new Map();let img=null,turn=0,zoom=1,x=0,y=0,source=null;
function bounds(){const swap=Math.abs(turn%180)===90,w=swap?img.naturalHeight:img.naturalWidth,h=swap?img.naturalWidth:img.naturalHeight,scale=Math.max(size/w,size/h)*zoom;return {scale,mx:Math.max(0,(w*scale-size)/2),my:Math.max(0,(h*scale-size)/2)}}
function draw(){if(!img)return;const b=bounds();x=Math.max(-b.mx,Math.min(b.mx,x));y=Math.max(-b.my,Math.min(b.my,y));ctx.setTransform(1,0,0,1,0,0);ctx.fillStyle="#fff";ctx.fillRect(0,0,size,size);ctx.translate(size/2+x,size/2+y);ctx.rotate(turn*Math.PI/180);ctx.scale(b.scale,b.scale);ctx.drawImage(img,-img.naturalWidth/2,-img.naturalHeight/2)}
function reset(){turn=0;zoom=1;x=y=0;draw()}
function magnify(ratio,old={x:size/2,y:size/2},next=old){const z=Math.max(1,Math.min(4,zoom*ratio)),r=z/zoom;x=next.x-size/2-(old.x-size/2-x)*r;y=next.y-size/2-(old.y-size/2-y)*r;zoom=z;draw()}
function open(src){const a=new Image();a.onload=()=>{if(a.naturalWidth*a.naturalHeight>16000000){status.textContent="Choose a smaller photo.";return}img=a;stage.hidden=tools.hidden=$("apply-photo").hidden=false;reset();status.textContent=""};a.onerror=()=>{img=null;stage.hidden=tools.hidden=$("apply-photo").hidden=true;status.textContent="Cannot read this image. Choose another PNG, JPEG or WebP.";};a.src=src}
$("choose-profile-photo").onclick=()=>{if(!d.open)d.showModal()};$("close-photo").onclick=()=>d.close();$("pick-photo").onclick=()=>file.click();$("adjust-photo")?.addEventListener("click",e=>open(e.currentTarget.dataset.src));
file.onchange=()=>{const f=file.files[0];if(!f)return;if((f.type&&!["image/png","image/jpeg","image/webp"].includes(f.type))||f.size>10000000){status.textContent="Choose a PNG, JPEG or WebP under 10 MB.";return}if(source)URL.revokeObjectURL(source);source=URL.createObjectURL(f);open(source)};
$("rotate-left").onclick=()=>{turn-=90;x=y=0;draw()};$("rotate-right").onclick=()=>{turn+=90;x=y=0;draw()};$("photo-reset").onclick=reset;$("zoom-in").onclick=()=>magnify(1.2);$("zoom-out").onclick=()=>magnify(1/1.2);
const pos=e=>{const r=canvas.getBoundingClientRect();return {x:(e.clientX-r.left)*size/r.width,y:(e.clientY-r.top)*size/r.height}},dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y),mid=(a,b)=>({x:(a.x+b.x)/2,y:(a.y+b.y)/2});
canvas.addEventListener("pointerdown",e=>{if(points.size>=2)return;canvas.setPointerCapture(e.pointerId);points.set(e.pointerId,pos(e))});canvas.addEventListener("pointermove",e=>{if(!points.has(e.pointerId))return;e.preventDefault();const before=[...points.values()],old=points.get(e.pointerId),n=pos(e);points.set(e.pointerId,n);const after=[...points.values()];if(after.length===1){x+=n.x-old.x;y+=n.y-old.y;draw()}else if(dist(...before)>.5)magnify(dist(...after)/dist(...before),mid(...before),mid(...after))});for(const event of ["pointerup","pointercancel","lostpointercapture"])canvas.addEventListener(event,e=>points.delete(e.pointerId));
canvas.addEventListener("wheel",e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.002),pos(e))},{passive:false});canvas.addEventListener("keydown",e=>{if(["+","=","-","ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key)){e.preventDefault();if(["+","=","-"].includes(e.key))magnify(e.key==="-"?1/1.15:1.15);else{x+=e.key==="ArrowLeft"?-12:e.key==="ArrowRight"?12:0;y+=e.key==="ArrowUp"?-12:e.key==="ArrowDown"?12:0;draw()}}});
$("apply-photo").onclick=()=>{if(!img)return;const b=$("apply-photo");b.disabled=true;canvas.toBlob(async blob=>{try{if(!blob)throw Error();invalidatePages(true);const form=$("photo-form"),data=new FormData();data.set("csrf",form.elements.csrf.value);data.set("return_to",form.elements.return_to?.value||location.pathname);data.set("photo",blob,"profile.jpg");const r=await fetch(form.action,{method:"POST",body:data,credentials:"same-origin"});if(!r.ok||!r.redirected)throw Error();location.assign(r.url)}catch{status.textContent="Could not save photo.";b.disabled=false}}, "image/jpeg",.9)};
d.addEventListener("close",()=>{points.clear();img=null;stage.hidden=tools.hidden=$("apply-photo").hidden=true;status.textContent="";if(source){URL.revokeObjectURL(source);source=null}file.value=""});
}

/* Signed-in navigation: bounded, private, in-memory snapshots of known GET
   views. No localStorage, Cache API, or service-worker storage of private HTML.
   Never prefetch practice starts, exam attempts, account security or code pages. */
const navSession=String(Date.now())+Math.random();
let navController=null,navGeneration=0,scrollTimer=0,renderedUrl=location.href;
const pageCache=new Map(), PAGE_TTL=180000, PAGE_LIMIT=24;
let warmTimer=0,warmEpoch=0;
function pageKey(href){const u=new URL(href,location.href);u.hash="";return u.href}
function cacheable(href){
 const u=new URL(href,location.href);
 if(u.origin!==location.origin||u.hash)return false;
 const q=[...u.searchParams.keys()];
 if(u.pathname==="/")return q.every(k=>k==="level");
 if(u.pathname==="/learn/")return q.every(k=>k==="tab")&&(!u.searchParams.has("tab")||["review","lessons"].includes(u.searchParams.get("tab")));
 if(u.pathname==="/learn/assessments")return q.every(k=>k==="tab")&&(!u.searchParams.has("tab")||["tests","tasks"].includes(u.searchParams.get("tab")));
 if(["/me","/account","/people","/learn/notifications","/learn/leaderboard","/learn/review"].includes(u.pathname))return !u.search;
 if(/^\/people\/\d+$/.test(u.pathname))return !u.search;
 if(/^\/learn\/(courses|lessons)\/\d+$/.test(u.pathname))return !u.search;
 return false;
}
function capturePage(doc){
 const main=doc.querySelector("main"),dock=doc.querySelector("nav.dock");
 if(!main||!dock||!doc.body.classList.contains("signed-in")||main.querySelector("script"))return null;
 return {main:main.cloneNode(true),dock:dock.cloneNode(true),bell:doc.querySelector(".header-tools .bell")?.cloneNode(true),bodyClass:doc.body.className,scope:doc.body.dataset.navScope,title:doc.title};
}
function validPage(page){return page&&page.scope&&page.scope===document.body.dataset.navScope}
function mayStore(page){return validPage(page)&&!page.main.querySelector(".message,#activation-code,#exam-clock,#practice-card,[data-nav-error]")}
function invalidatePages(broadcast=false){
 ++warmEpoch;clearTimeout(warmTimer);
 for(const entry of pageCache.values())entry.controller?.abort();
 pageCache.clear();profileBadgeCache.clear();
 if(broadcast){try{localStorage.setItem("jl-nav-change",String(Date.now())+Math.random())}catch{}}
}
window.addEventListener("storage",e=>{if(e.key==="jl-nav-change")invalidatePages()});
function storePage(href,page){
 if(!cacheable(href)||!mayStore(page))return;
 const key=pageKey(href);pageCache.delete(key);
 pageCache.set(key,{page,at:Date.now()});
 while(pageCache.size>PAGE_LIMIT){const k=pageCache.keys().next().value;pageCache.get(k)?.controller?.abort();pageCache.delete(k)}
}
function getPageEntry(href){
 const key=pageKey(href),e=pageCache.get(key);
 if(!e)return null;
 const expiry=Number(e.page?.main.querySelector("[data-invite-expiry]")?.dataset.inviteExpiry||0);
 if(Date.now()-e.at>PAGE_TTL||(expiry&&e.at<expiry*1000&&Date.now()>=expiry*1000)){e.controller?.abort();pageCache.delete(key);return null}
 return e;
}
async function requestPage(href,signal){
 const response=await fetch(href,{credentials:"same-origin",cache:"no-store",signal,headers:{Accept:"text/html","X-JustLearn-Navigation":"1"}});
 if(!response.ok||!response.headers.get("content-type")?.includes("text/html"))return {page:null,url:href};
 const doc=new DOMParser().parseFromString(await response.text(),"text/html");
 const page=capturePage(doc);if(page)page.preserveBell=true;
 return {page,url:response.url||href};
}
function warmPage(href){
 if(!cacheable(href)||!canSoftNavigate()||document.hidden||navigator.connection?.saveData||navigator.onLine===false)return Promise.resolve(null);
 const key=pageKey(href),old=getPageEntry(key);
 if(old)return old.promise||Promise.resolve({page:old.page,url:key});
 if(key===pageKey(renderedUrl))return Promise.resolve(null);
 const epoch=warmEpoch,controller=new AbortController(),entry={controller,at:Date.now()};
 entry.promise=requestPage(key,controller.signal).then(result=>{
  if(epoch===warmEpoch&&pageCache.get(key)===entry){pageCache.delete(key);if(pageKey(result.url)===key)storePage(key,result.page)}
  return result;
 }).catch(()=>{if(pageCache.get(key)===entry)pageCache.delete(key);return null});
 pageCache.set(key,entry);
 while(pageCache.size>PAGE_LIMIT){const k=pageCache.keys().next().value;pageCache.get(k)?.controller?.abort();pageCache.delete(k)}
 return entry.promise;
}
function scheduleWarm(){
 clearTimeout(warmTimer);
 if(!canSoftNavigate()||document.hidden||document.body.classList.contains("view-session")||document.getElementById("exam-clock"))return;
 const epoch=warmEpoch;
 warmTimer=setTimeout(async()=>{
  const urls=[...document.querySelectorAll("nav.dock a,.learn-tabs a,.assessment-tabs a")].map(a=>a.href).filter(cacheable);
  const nearby=[...document.querySelectorAll("main a[href]")].filter(a=>!a.hidden&&a.getBoundingClientRect().height>0).map(a=>a.href).filter(u=>cacheable(u)&&/^(\/people\/\d+|\/learn\/(courses|lessons)\/\d+)$/.test(new URL(u).pathname)).slice(0,2);
  const unique=[...new Set([...urls,...nearby])].filter(u=>pageKey(u)!==pageKey(renderedUrl));
  for(let i=0;i<unique.length;i+=2){
   if(epoch!==warmEpoch||document.hidden||navController||practiceBusy)return;
   await Promise.all(unique.slice(i,i+2).map(warmPage));
  }
 },350);
}
document.addEventListener("pointerover",e=>{const a=e.target.closest?.("a[href]");if(a&&e.pointerType!=="touch")warmPage(a.href)},{passive:true});
document.addEventListener("pointerdown",e=>{const a=e.target.closest?.("a[href]");if(a)warmPage(a.href)},{passive:true});
document.addEventListener("visibilitychange",()=>{if(document.hidden)invalidatePages();else scheduleWarm()});

function canSoftNavigate(){
 return document.body.classList.contains("signed-in")&&!practiceBusy&&!document.querySelector("form[data-pending]")&&!sheet?.open;
}
const profileBadgeCache=new Map();
function loadProfileBadges(){
 const target=document.querySelector("[data-profile-badges]");if(!target)return;
 const url=target.dataset.profileBadges,old=profileBadgeCache.get(url);
 const promise=old&&Date.now()-old.at<180000?old.promise:fetch(url,{credentials:"same-origin",cache:"no-store"})
  .then(r=>{if(!r.ok)throw Error("Badges unavailable");return r.json()});
 if(!old||promise!==old.promise)profileBadgeCache.set(url,{at:Date.now(),promise});
 promise.then(data=>{
  if(!target.isConnected)return;
  if(data.badges?.length){target.className="profile-badges";for(const badge of data.badges){const span=document.createElement("span");span.textContent="★ "+badge;target.append(span)}}
 }).catch(()=>profileBadgeCache.delete(url));
}
function initPage(){
 window.initWorkbook?.();
 syncActionLabels(root.dataset.actionLabels==="shown");
 document.querySelectorAll(".dock a").forEach(a=>{
  const label=a.querySelector(".action-label")?.textContent.trim();
  if(label){a.title=label;a.setAttribute("aria-label",label)}
 });
 loadProfileBadges();initForms();initFlashcard();initAutoSubmit();initExamClock();initDetails();initPeople();
 liveCredentials();themeSelects();initPhoneAlerts();initPhoto();initCopyCode();themeLabel();prefetchCards();
}
function saveScroll(){
 if(window.history.state?.jlNav===navSession){
  if(window.history.state.jlScroll!==window.scrollY){try{window.history.replaceState({...window.history.state,jlScroll:window.scrollY},"")}catch{}}
 }
}
function updateShell(page,{cached=false}={}){
 const oldBell=document.querySelector(".header-tools .bell"),newBell=page.bell?.cloneNode(true);
 if(!cached){if(oldBell&&newBell){if(oldBell.outerHTML!==newBell.outerHTML)oldBell.replaceWith(newBell)}
 else if(oldBell)oldBell.remove();
 else if(newBell)document.getElementById("theme")?.before(newBell)}
 const oldDock=document.querySelector("nav.dock"),newDock=page.dock.cloneNode(true);
 if(!oldDock||!newDock)return;
 const current=[...oldDock.querySelectorAll("a")],next=[...newDock.querySelectorAll("a")];
 if(current.length!==next.length||current.some((a,i)=>a.getAttribute("href")!==next[i].getAttribute("href"))){oldDock.replaceWith(newDock);return}
 current.forEach((a,i)=>{const value=next[i].getAttribute("aria-current");if(value)a.setAttribute("aria-current",value);else a.removeAttribute("aria-current")});
}
// Show the selected person immediately while the private profile is fetched.
function previewPerson(href){
 const url=new URL(href,location.href);
 if(!/^\/people\/\d+$/.test(url.pathname))return;
 const row=[...document.querySelectorAll(".directory-row")].find(a=>a.href===url.href);
 const main=document.querySelector("main");
 if(!row||!main)return;
 const title=document.createElement("h1"),name=row.querySelector(".row-copy strong");
 if(!name)return;
 title.textContent=name.textContent;
 const back=document.createElement("a");back.href="/people";back.className="button-link";back.textContent="‹ People";
 const heading=document.createElement("div");heading.className="profile-heading person-detail";
 const avatar=row.querySelector(".directory-avatar");if(avatar)heading.append(avatar.cloneNode(true));
 const detail=document.createElement("span");detail.textContent=row.querySelector(".row-copy small")?.textContent||"";heading.append(detail);
 const status=document.createElement("p");status.setAttribute("role","status");status.textContent="Loading profile details…";
 const preview=document.createElement("main");preview.append(back,title,heading,status);main.replaceWith(preview);
 return true;
}
function previewSettings(href){
 const url=new URL(href,location.href);
 if(url.pathname!=="/account"||url.search||!document.querySelector("main"))return false;
 const main=document.createElement("main"),title=document.createElement("h1"),status=document.createElement("p");
 title.textContent="Account & security";status.textContent="Loading settings…";status.setAttribute("role","status");
 main.append(title,status);document.querySelector("main").replaceWith(main);return true;
}
function previewDestination(href){return previewPerson(href)||previewSettings(href)}
async function softNavigate(href,{pop=false,scroll=0}={}){
 const url=new URL(href,location.href);
 if(url.origin!==location.origin)return;
 if(!pop)saveScroll();
 if(!pop&&url.href===renderedUrl&&!navController)return;
 navController?.abort();
 const controller=new AbortController(),generation=++navGeneration;
 navController=controller;
 clearCardCache();
 const progress=setTimeout(()=>{if(generation===navGeneration)root.classList.add("jl-navigating")},180);
 let previewed=false;
 const fallback=target=>{if(previewed){location.replace(target);return}if(pop){if(target!==location.href)location.replace(target);else location.reload()}else location.assign(target)};
 try{
  const entry=cacheable(url.href)?getPageEntry(url.href):null;
  let result,cached=false;
  if(entry?.page){
   result={page:entry.page,url:url.href};cached=true;
   if(Date.now()-entry.at>15000){
    const epoch=warmEpoch;
    requestPage(url.href).then(fresh=>{if(epoch===warmEpoch&&pageCache.get(pageKey(url.href))===entry&&pageKey(fresh.url)===pageKey(url.href))storePage(url.href,fresh.page)}).catch(()=>{});
   }
  }
  else if(entry?.promise){
   if(!pop&&previewDestination(url.href)){
    previewed=true;window.history.pushState({jlNav:navSession,jlScroll:0},"",url.href);window.scrollTo(0,0);
   }
   result=await entry.promise;
  }
  if(generation!==navGeneration)return;
  if(!result){
   if(!pop&&!previewed&&previewDestination(url.href)){
    previewed=true;window.history.pushState({jlNav:navSession,jlScroll:0},"",url.href);window.scrollTo(0,0);
   }
   result=await requestPage(url.href,controller.signal);
  }
  if(generation!==navGeneration)return;
  const page=result.page,old=document.querySelector("main");
  if(!validPage(page)||!old){invalidatePages();fallback(result.url||url.href);return}
  if(!cached&&pageKey(result.url)===pageKey(url.href))storePage(url.href,page);
  const next=page.main.cloneNode(true);
  clearInterval(examTimer);examTimer=0;
  document.querySelector("#photo-dialog[open]")?.close();
  const finalUrl=new URL(result.url||url.href);finalUrl.hash=url.hash;
  const state={jlNav:navSession,jlScroll:pop?scroll:0};
  if(pop||previewed)window.history.replaceState(state,"",finalUrl.href);else window.history.pushState(state,"",finalUrl.href);
  document.body.className=page.bodyClass;
  document.title=page.title;
  updateShell(page,{cached:cached||page.preserveBell});
  next.classList.add("jl-fast-page");
  old.replaceWith(next);
  renderedUrl=location.href;
  initPage();
  if(!pop&&finalUrl.hash){let target;try{target=document.getElementById(decodeURIComponent(finalUrl.hash.slice(1)))}catch{}if(target)target.scrollIntoView();else window.scrollTo(0,0)}
  else window.scrollTo(0,pop?scroll:0);
 }catch(error){
  if(generation!==navGeneration||error.name==="AbortError")return;
  if(error instanceof TypeError&&document.body.dataset.navScope){location.assign("/offline");return}
  if(pop||location.href!==renderedUrl){fallback(url.href);return}
  const main=document.querySelector("main");if(main){let notice=main.querySelector("[data-nav-error]");if(!notice){notice=document.createElement("p");notice.className="message";notice.dataset.navError="1";notice.setAttribute("role","alert");main.prepend(notice)}notice.textContent="Could not open the page. Check your connection and try again."}
 }finally{
  clearTimeout(progress);
  if(generation===navGeneration){navController=null;root.classList.remove("jl-navigating");if(document.querySelector("a.card-nav"))prefetchCards();scheduleWarm()}
 }
}
if(document.body.classList.contains("signed-in"))storePage(location.href,capturePage(document));
initPage();scheduleWarm();
if(document.body.classList.contains("signed-in")){
 window.history.replaceState({...window.history.state,jlNav:navSession,jlScroll:window.scrollY},"");
 if("scrollRestoration" in window.history)window.history.scrollRestoration="manual";
 window.addEventListener("scroll",()=>{if(scrollTimer)return;const href=location.href;scrollTimer=setTimeout(()=>{scrollTimer=0;if(location.href===href&&!navController)saveScroll()},300)},{passive:true});
 window.addEventListener("popstate",e=>{
  if(e.state?.jlNav!==navSession||!canSoftNavigate()){location.reload();return}
  softNavigate(location.href,{pop:true,scroll:e.state.jlScroll||0});
 });
}
document.addEventListener("click",event=>{
 const link=event.target.closest?.("a[href]");
 if(!link||event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey||link.target&&link.target!=="_self"||link.hasAttribute("download")||link.hasAttribute("data-native-navigation"))return;
 const url=new URL(link.href,location.href);
 if(url.origin!==location.origin||!["http:","https:"].includes(url.protocol))return;
 if(url.pathname===location.pathname&&url.search===location.search){
  if(!url.hash&&canSoftNavigate()){event.preventDefault();if(navController&&location.href!==renderedUrl){softNavigate(url.href,{pop:true,scroll:window.history.state?.jlScroll||0});return}if(navController){++navGeneration;navController.abort();navController=null;root.classList.remove("jl-navigating");prefetchCards()}}
  return;
 }
 if(!canSoftNavigate()){root.classList.add("jl-navigating");return}
 event.preventDefault();softNavigate(url.href);
});
window.addEventListener("pagehide",()=>{invalidatePages();navController?.abort();clearInterval(examTimer)});
window.addEventListener("pageshow",event=>{root.classList.remove("jl-navigating");if(event.persisted){initExamClock();prefetchCards();scheduleWarm()}});
