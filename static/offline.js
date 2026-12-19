(async()=>{
 const store=window.JLStore,status=document.getElementById("offline-status"),content=document.getElementById("offline-content");
 const element=(tag,text,cls)=>{const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e};
 let scope,pack,objectUrl;
 function clear(){content.replaceChildren();if(objectUrl){URL.revokeObjectURL(objectUrl);objectUrl=null}}
 async function cardView(cards,index,flipped=false){
  clear();
  if(index>=cards.length){content.append(element("p","Study session complete.","panel"));return}
  const card=cards[index],panel=element("section",null,"panel stack");
  panel.append(element("small",(index+1)+" / "+cards.length));
  const side=flipped?"back":"front";
  panel.append(element("h2",card[side]));
  content.append(panel);
  const imgUrl=card[side+"_url"];
  if(imgUrl){
   const image=await store.get("images",scope+":"+imgUrl);
   if(image&&panel.isConnected){objectUrl=URL.createObjectURL(image.blob);const img=element("img");img.alt="";img.src=objectUrl;panel.append(img)}
  }
  if(!flipped){
   const b=element("button","Flip card","primary");b.onclick=()=>cardView(cards,index,true);panel.append(b);
  }else{
   for(const [label,known] of [["Study again",0],["Know it",1]]){
    const b=element("button",label);b.onclick=async()=>{
     for(const button of panel.querySelectorAll("button"))button.disabled=true;
     try{
      const key=crypto.randomUUID();
      await store.put("events",key,{key,scope,card_id:card.id,known,time:Math.floor(Date.now()/1000)});
      await cardView(cards,index+1);
     }catch{status.textContent="Could not save this review. Please try again.";for(const button of panel.querySelectorAll("button"))button.disabled=false}
    };panel.append(b);
   }
  }
 }
 try{
  scope=await store.get("meta","scope");pack=await store.get("packs","current");
  if(!scope||!pack||pack.scope!==scope){status.textContent="No saved materials. Sign in online and open Learn first.";return}
  const rejected=await store.get("meta","rejected");
  status.textContent="Saved flashcards are available on this device. Reviews sync when you reconnect."+(rejected?" Some earlier reviews could not be synced because access changed.":"");
  const decks=new Map();
  for(const c of pack.cards){if(!decks.has(c.deck_id))decks.set(c.deck_id,[]);decks.get(c.deck_id).push(c)}
  for(const cards of decks.values()){
   const c=cards[0],b=element("button",c.course_title+" · "+c.lesson_title+" · "+c.deck_title+" ("+cards.length+")","button-link");
   b.onclick=()=>cardView(cards,0);content.append(b);
  }
  if(!decks.size)content.append(element("p","No unlocked flashcards were saved."));
  const forget=element("button","Remove saved materials from this device");
  forget.onclick=async()=>{if(confirm("Remove saved materials and any unsynced reviews?")){await store.clear();location.reload()}};
  content.append(forget);
 }catch{status.textContent="Device storage is unavailable."}
})();
