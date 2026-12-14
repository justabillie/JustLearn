const root = document.documentElement;
const themes = ["system","light","dark"];
try { const t=localStorage.getItem("jl-theme"); if(themes.includes(t))root.dataset.theme=t; } catch {}
document.getElementById("theme")?.addEventListener("click",()=>{
  const t=themes[(themes.indexOf(root.dataset.theme)+1)%themes.length];root.dataset.theme=t;
  try{localStorage.setItem("jl-theme",t)}catch{}
  document.getElementById("theme").setAttribute("aria-label","Appearance: "+t+". Change appearance");
});
document.getElementById("copy-code")?.addEventListener("click",async()=>{
  const status=document.getElementById("copy-status");
  try{await navigator.clipboard.writeText(document.getElementById("activation-code").textContent);status.textContent="Copied."}
  catch{status.textContent="Clipboard unavailable. Select the code and copy manually."}
});
const loading=document.getElementById("loading"),back=document.getElementById("back-trail").getContext("2d"),front=document.getElementById("front-trail").getContext("2d");
let frame=0,history=[],last=0,angle=0,tilt=-.6;
const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
function animate(t){
  if(loading.hidden)return;
  const dt=last?Math.min((t-last)/1000,.04):.016;last=t;
  angle+=(2.6+1.2*Math.sin(angle))*dt;tilt+=dt*.6;
  const u=106*Math.cos(angle),v=30*Math.sin(angle);
  const p={x:140+u*Math.cos(tilt)-v*Math.sin(tilt),y:115+u*Math.sin(tilt)+v*Math.cos(tilt),z:Math.sin(angle),t};
  history.push(p);history=history.filter(q=>t-q.t<750);
  for(const [ctx,isFront] of [[back,false],[front,true]]){
    ctx.clearRect(0,0,280,230);ctx.lineCap="round";
    for(let i=1;i<history.length;i++){
      const a=history[i-1],b=history[i];if((a.z>=0)!==isFront||(b.z>=0)!==isFront)continue;
      const f=Math.max(0,1-(t-b.t)/750);ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);
      for(const [rgb,width,opacity] of [["38,105,190",10,.40],["65,169,222",6,.85],["169,225,246",2,.9]]){
        ctx.strokeStyle="rgba("+rgb+","+f*f*opacity+")";ctx.lineWidth=1+f*width;ctx.stroke();
      }
    }
    if((p.z>=0)===isFront){ctx.fillStyle="#52a7de";ctx.beginPath();ctx.arc(p.x,p.y,6,0,Math.PI*2);ctx.fill()}
  }
  frame=requestAnimationFrame(animate);
}
document.querySelectorAll("form").forEach(form=>form.addEventListener("submit",(event)=>{
  if((form.dataset.confirm || event.submitter?.dataset.submitConfirm) && !window.confirm(form.dataset.confirm || event.submitter.dataset.submitConfirm)){event.preventDefault();return;}

  loading.hidden=false;if(!reduced){cancelAnimationFrame(frame);history=[];last=0;frame=requestAnimationFrame(animate)}
}));
window.addEventListener("pageshow",()=>{loading.hidden=true;cancelAnimationFrame(frame)});

const flashcard=document.getElementById("practice-card");if(flashcard){let x=0,y=0,drag=false,ignoreClick=false;const flip=()=>{const f=document.getElementById("card-front"),b=document.getElementById("card-back");f.hidden=!f.hidden;b.hidden=!b.hidden};flashcard.addEventListener("click",()=>{if(!ignoreClick)flip();ignoreClick=false});flashcard.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();flip()}});flashcard.addEventListener("pointerdown",e=>{x=e.clientX;y=e.clientY;drag=true;ignoreClick=false;flashcard.setPointerCapture(e.pointerId)});flashcard.addEventListener("pointerup",e=>{if(!drag)return;drag=false;const dx=e.clientX-x,dy=e.clientY-y;if(Math.abs(dx)>65&&Math.abs(dx)>Math.abs(dy)*1.5){ignoreClick=true;document.getElementById("rate-form").requestSubmit(document.getElementById(dx>0?"known":"not-known"))}});flashcard.addEventListener("pointercancel",()=>{drag=false});}

const clock=document.getElementById("exam-clock");if(clock){const end=Number(clock.dataset.deadline),start=Number(clock.dataset.serverNow),base=performance.now();let expired=false;function tick(){const left=Math.max(0,Math.ceil(end-start-(performance.now()-base)/1000));clock.textContent="Time left: "+Math.floor(left/60)+":"+String(left%60).padStart(2,"0");if(left===0&&!expired){expired=true;document.getElementById("exam-form").requestSubmit()}}tick();setInterval(tick,250)}

if("serviceWorker" in navigator && window.isSecureContext){navigator.serviceWorker.register("/service-worker.js").catch(()=>{});}
