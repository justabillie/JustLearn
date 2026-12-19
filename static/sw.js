/* Cache public assets only. Private study data is managed separately in IndexedDB. */
const PUBLIC="jl-public-19";
const SHELL=["/static/offline.html","/static/offline-store.js","/static/offline.js","/static/offline-sync.js","/static/theme.js","/static/style.css"];
self.addEventListener("install",e=>e.waitUntil((async()=>{const c=await caches.open(PUBLIC);await c.addAll(SHELL);await self.skipWaiting()})()));
self.addEventListener("activate",e=>e.waitUntil((async()=>{for(const k of await caches.keys())if(k.startsWith("jl-public-")&&k!==PUBLIC)await caches.delete(k);await self.clients.claim()})()));
self.addEventListener("fetch",e=>{
 const r=e.request,u=new URL(r.url);
 if(r.method!=="GET"||u.origin!==self.location.origin)return;
 if(r.mode==="navigate"){
  e.respondWith(fetch(r).catch(async()=>{const c=await caches.open(PUBLIC);return await c.match("/static/offline.html")||Response.error()}));return;
 }
 if(u.pathname.startsWith("/static/")){
  e.respondWith((async()=>{const c=await caches.open(PUBLIC),hit=await c.match(r);if(hit)return hit;
   const response=await fetch(r);if(response.ok&&response.type==="basic")await c.put(r,response.clone());return response})());
 }
});
self.addEventListener("push",e=>{
 let d={};try{d=e.data?.json()||{}}catch{}
 const path=typeof d.url==="string"&&d.url.startsWith("/")&&!d.url.startsWith("//")?d.url:"/learn/?tab=review";
 e.waitUntil(self.registration.showNotification(d.title||"JustLearn",{body:d.body||"Time to study",tag:d.tag||"justlearn",icon:"/static/logo-crisp.svg",data:{url:path},silent:false}));
});
self.addEventListener("notificationclick",e=>{
 e.notification.close();const path=e.notification.data?.url||"/learn/?tab=review",target=new URL(path,self.location.origin);
 if(target.origin!==self.location.origin)return;
 e.waitUntil((async()=>{const windows=await self.clients.matchAll({type:"window",includeUncontrolled:true});for(const w of windows)if(w.url===target.href){await w.focus();return}await self.clients.openWindow(target.href)})());
});
