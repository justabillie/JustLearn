/* Private study data stays in IndexedDB and is removed on sign out. */
window.JLStore=(()=>{
 let opening;
 function open(){
  if(!opening)opening=new Promise((resolve,reject)=>{
   const r=indexedDB.open("justlearn-offline",1);
   r.onupgradeneeded=()=>{for(const name of ["meta","packs","events","images"])r.result.createObjectStore(name)};
   r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);
  });
  return opening;
 }
 async function run(names,mode,action){
  const db=await open();
  return new Promise((resolve,reject)=>{
   const tx=db.transaction(names,mode);let result;
   const req=action(tx,v=>{result=v});
   if(req)req.onsuccess=()=>{result=req.result};
   tx.oncomplete=()=>resolve(result);tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||Error("Storage aborted"));
  });
 }
 const get=(s,k)=>run([s],"readonly",t=>t.objectStore(s).get(k));
 const put=(s,k,v)=>run([s],"readwrite",t=>{t.objectStore(s).put(v,k)});
 const del=(s,k)=>run([s],"readwrite",t=>{t.objectStore(s).delete(k)});
 const all=s=>run([s],"readonly",t=>t.objectStore(s).getAll());
 const clear=()=>run(["meta","packs","events","images"],"readwrite",t=>{for(const n of ["meta","packs","events","images"])t.objectStore(n).clear()});
 async function scope(value){
  if(await get("meta","scope")!==value){await clear();await put("meta","scope",value)}
 }
 return {get,put,del,all,clear,scope};
})();
