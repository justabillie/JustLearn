/* Network-first only: never cache authenticated pages, images, or answers. */
self.addEventListener("install",e=>self.skipWaiting());
self.addEventListener("activate",e=>e.waitUntil(self.clients.claim()));
self.addEventListener("fetch",e=>{
 if(e.request.mode!=="navigate"||e.request.method!=="GET")return;
 e.respondWith(fetch(e.request).catch(()=>new Response("<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>JustLearn offline</title><h1>JustLearn</h1><p>Reconnect to the internet to continue. Your saved learning records are on the server.</p>",{headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"}})));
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
