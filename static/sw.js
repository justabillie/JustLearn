/* Network-first only: never cache authenticated pages, images, or answers. */
self.addEventListener("install",e=>self.skipWaiting());
self.addEventListener("activate",e=>e.waitUntil(self.clients.claim()));
self.addEventListener("fetch",e=>{
 if(e.request.mode!=="navigate"||e.request.method!=="GET")return;
 e.respondWith(fetch(e.request).catch(()=>new Response("<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>JustLearn offline</title><h1>JustLearn</h1><p>Reconnect to the internet to continue. Your saved learning records are on the server.</p>",{headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"}})));
});
