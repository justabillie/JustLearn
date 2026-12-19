(()=>{
 const store=window.JLStore,pageScope=document.body.dataset.navScope,offlinePage=!!document.getElementById("offline-content");
 if(!store)return;
 window.jlClearOffline=()=>store.clear().catch(()=>{});
 if(!pageScope&&!offlinePage){
  if(document.body.classList.contains("page-login")||document.body.classList.contains("page-activate"))store.clear().catch(()=>{});
  return;
 }
 if(pageScope&&!document.body.classList.contains("role-student")){
  store.clear().catch(()=>{});return;
 }
 let busy=false;
 async function update(force=false){
  if(busy||!navigator.onLine)return;
  busy=true;
  try{
   const scope=pageScope||await store.get("meta","scope");
   if(!scope)return;
   const pending=(await store.all("events")).filter(e=>e.scope===scope).sort((a,b)=>a.time-b.time);
   const last=await store.get("meta","updated");
   if(!force&&!pending.length&&last&&Date.now()-last<300000&&await store.get("meta","scope")===scope)return;
   const response=await fetch("/learn/offline-pack",{cache:"no-store",credentials:"same-origin"});
   if(!response.ok||!response.headers.get("content-type")?.includes("application/json"))return;
   let pack=await response.json();
   if(pack.scope!==scope)return;
   await store.scope(scope);
   let rejected=0;
   for(let i=0;i<pending.length;i+=100){
    const batch=pending.slice(i,i+100);
    const r=await fetch("/learn/offline-sync",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json","X-CSRF-Token":pack.csrf},body:JSON.stringify({scope,events:batch})});
    if(!r.ok)throw Error("Sync failed");
    const result=await r.json();
    for(const key of [...result.accepted,...result.rejected])await store.del("events",key);
    rejected+=result.rejected.length;
   }
   if(rejected)await store.put("meta","rejected",rejected);
   if(pending.length){
    const r=await fetch("/learn/offline-pack",{cache:"no-store",credentials:"same-origin"});
    if(!r.ok)throw Error("Refresh failed");
    pack=await r.json();if(pack.scope!==scope)return;
   }
   delete pack.csrf;
   if(await store.get("meta","scope")!==scope)return;
   await store.put("packs","current",pack);
   document.querySelectorAll("[data-offline-ready]").forEach(e=>e.textContent="Offline study ready");
   const urls=[...new Set(pack.cards.flatMap(c=>[c.front_url,c.back_url]).filter(Boolean))];
   let index=0;
   async function download(){
    while(index<urls.length&&navigator.onLine){
     const url=urls[index++],key=scope+":"+url;
     try{
      const existing=await store.get("images",key);
      if(existing&&Date.now()-existing.at<86400000)continue;
      const r=await fetch(url,{credentials:"same-origin",cache:"no-store"});
      if(r.ok&&r.headers.get("content-type")?.startsWith("image/")&&await store.get("meta","scope")===scope)
       await store.put("images",key,{blob:await r.blob(),at:Date.now()});
     }catch{}
    }
   }
   await Promise.all(Array.from({length:3},download));
   await store.put("meta","updated",Date.now());
  }catch{}finally{busy=false}
 }
 const schedule=()=>setTimeout(()=>update(),1800);
 if("requestIdleCallback" in window)requestIdleCallback(schedule,{timeout:5000});else schedule();
 window.addEventListener("online",()=>update(true));
 setInterval(()=>{if(!document.hidden)update()},300000);
 document.addEventListener("visibilitychange",()=>{if(!document.hidden)update()});
})();
