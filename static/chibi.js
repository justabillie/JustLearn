/* Small, dependency-free orthographic 3D mesh renderer. No external assets.
   The sphere and box surfaces are projected from 3D coordinates, not flipped 2D sprites. */
(()=>{
const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches, clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
const V=(x,y,z)=>[x,y,z],add=(a,b)=>a.map((v,i)=>v+b[i]),mul=(a,b)=>a.map((v,i)=>v*b),sub=(a,b)=>a.map((v,i)=>v-b[i]),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],norm=a=>mul(a,1/(Math.hypot(...a)||1));
function rotate(p,a){return [p[0]*Math.cos(a)+p[2]*Math.sin(a),p[1],-p[0]*Math.sin(a)+p[2]*Math.cos(a)]}
const light=norm([-0.5,0.8,1.1]);
function mesh(){const faces=[];return {
 faces,
 sphere(x,y,z,rx,ry,rz,color,detail=10,tilt=0){const center=V(x,y,z);function point(i,j){const phi=Math.PI*i/detail,theta=2*Math.PI*j/(detail*2);let p=[rx*Math.sin(phi)*Math.cos(theta),ry*Math.cos(phi),rz*Math.sin(phi)*Math.sin(theta)];return add(center,[p[0]*Math.cos(tilt)-p[1]*Math.sin(tilt),p[0]*Math.sin(tilt)+p[1]*Math.cos(tilt),p[2]])}for(let i=0;i<detail;i++)for(let j=0;j<detail*2;j++){faces.push({p:[point(i,j),point(i+1,j),point(i+1,j+1),point(i,j+1)],color,center})}},
 box(x,y,z,w,h,d,color,tilt=0){const c=[x,y,z],pts=[];for(const yy of [-1,1])for(const zz of [-1,1])for(const xx of [-1,1]){const a=xx*w/2,b=yy*h/2;pts.push(add(c,[a*Math.cos(tilt)-b*Math.sin(tilt),a*Math.sin(tilt)+b*Math.cos(tilt),zz*d/2]))}for(const ids of [[0,1,3,2],[4,6,7,5],[0,4,5,1],[2,3,7,6],[0,2,6,4],[1,5,7,3]])faces.push({p:ids.map(i=>pts[i]),color,center:c})},
 ring(x,y,z,r,t,color){const c=[x,y,z];for(let i=0;i<24;i++){let a=i*Math.PI/12,b=(i+1)*Math.PI/12;const p=(v,rr)=>[x+rr*Math.cos(v),y+rr*Math.sin(v),z];faces.push({p:[p(a,r+t),p(b,r+t),p(b,r-t),p(a,r-t)],color,center:[x,y,z-.1]})}},
 star(x,y,z,r,color){const pts=[];for(let i=0;i<10;i++){let a=Math.PI/2+i*Math.PI/5,s=i%2?r*.42:r;pts.push([x+s*Math.cos(a),y+s*Math.sin(a),z])}faces.push({p:pts,color,center:[x,y,z-.1]})}
}}
function item(m,id,category,thumb=false){
 const s=(...args)=>m.sphere(...args),b=(...args)=>m.box(...args);
 if(id==="beret"){s(0,3.72,0,1.04,.26,.86,"#6389bd");s(.12,3.92,0,.07,.12,.07,"#365d90")}
 if(id==="headphones"){for(let i=0;i<=12;i++){let a=i*Math.PI/12;s(.99*Math.cos(a),2.86+.99*Math.sin(a),0,.10,.10,.12,"#c8d9eb",5)}for(const x of [-1,1]){s(x,2.85,0,.18,.36,.32,"#3970ae");s(x*1.1,2.85,0,.11,.28,.25,"#a0c3e2")}}
 if(id==="crown"){b(0,3.58,0,1.6,.27,1.18,"#c99a48");for(const x of [-.62,0,.62]){m.star(x,3.9,.63,.28,"#f4d57d");s(x,3.79,0,.11,.24,.12,"#e0b65f")}}
 if(id==="glasses"||id==="star_glasses"){for(const x of [-.35,.35]){if(id==="glasses")m.ring(x,2.91,.88,.28,.037,"#697687");else{m.star(x,2.91,.90,.34,"#ddb758");m.star(x,2.91,.91,.22,"#c4e3f7")}}b(0,2.94,.88,.18,.06,.06,"#6e7d90")}
 if(category==="Outfit"){const color=id==="kimono"?"#ce819f":id==="uniform"?"#334d79":"#82add5";s(0,1.43,0,.63,.64,.43,color);s(-.59,1.52,.04,.24,.43,.24,color,8,-.35);s(.59,1.52,.04,.24,.43,.24,color,8,.35);if(id==="kimono"){b(0,1.26,.42,1,.20,.12,"#e7bc65");b(0,1.62,.43,.13,.65,.06,"#f4e8dd",-.65);m.star(.30,1.56,.49,.13,"#f6d6e1")}else if(id==="uniform"){b(0,1.64,.43,.35,.44,.10,"#f1f3f8");m.star(0,1.75,.5,.17,"#dca563")}else b(0,1.88,.30,.56,.12,.15,"#bed9ee")}
 if(id==="book"){b(.47,1.39,.62,.53,.66,.17,"#2f6b9c",-.15);b(.48,1.39,.73,.44,.58,.06,"#e9e8db",-.15)}
 if(id==="wand"){b(.73,1.73,.65,.09,.91,.09,"#6398c4",-.3);m.star(.87,2.19,.68,.31,"#f1c45c")}
 if(id==="bag"){s(.55,1.19,.42,.35,.37,.25,"#bd946c");b(.55,1.32,.65,.57,.23,.07,"#d8b58d");b(.55,1.24,.70,.10,.14,.04,"#e9d19a")}
 if(category==="Animation"&&thumb){if(id==="wave"){s(0,2.5,.2,.23,.50,.12,"#e7bfa5");for(let j=0;j<4;j++)s(-.19+j*.13,2.98,.2,.07,.24,.08,"#e7bfa5")}else{m.star(0,2.6,.1,.62,id==="bow"?"#82b7df":"#e2bd64");m.star(.65,3,.1,.2,"#b4d7ee")}}
 if(category==="Access"&&thumb){s(0,2.6,0,.66,.66,.66,"#83b2d4");for(let i=0;i<24;i++){let a=i*Math.PI/12;s(.86*Math.cos(a),2.6+.27*Math.sin(a),.86*Math.sin(a),.045,.045,.045,"#356898",4)}}
}
function avatar(eq,anim="",t=0){
 const m=mesh(),s=(...args)=>m.sphere(...args);
 s(-.29,.47,0,.23,.45,.23,"#495c79");s(.29,.47,0,.23,.45,.23,"#495c79");s(-.30,.15,.13,.30,.18,.37,"#36495e");s(.30,.15,.13,.30,.18,.37,"#36495e");
 item(m,eq.Outfit||"sweater","Outfit");
 s(-.72,1.26,.06,.18,.18,.18,"#efc7ad");s(.72,1.26,.06,.18,.18,.18,"#efc7ad");
 if(anim==="wave"){s(.89,2.03,.11,.18,.34,.16,"#efc7ad",8,Math.sin(t*5)*.45)}
 s(0,2.75,0,1.0,1.03,.88,"#34445f",16);s(0,2.68,.25,.83,.83,.66,"#efc7ad",16);
 for(const x of [-.8,.8])s(x,2.68,.21,.17,.22,.16,"#e6bda6");
 for(let i=0;i<7;i++){let x=(i-3)*.23;s(x,3.35-.13*Math.abs(x),.50,.29,.38,.38,"#384a68",10,-.26)}
 for(const x of [-.34,.34]){s(x,2.77,.849,.115,.18,.06,"#27374b",10);s(x-.028,2.83,.901,.04,.05,.024,"#ffffff",6);s(x*1.5,2.48,.79,.13,.055,.025,"#dca2a5",8)}
 s(0,2.40,.849,.105,.045,.035,"#9d6471",8);
 for(const cat of ["Headwear","Face","Prop"])if(eq[cat])item(m,eq[cat],cat);
 return m;
}
function color(hex,f){const n=parseInt(hex.slice(1),16);const a=[n>>16&255,n>>8&255,n&255];return "rgb("+a.map(v=>Math.round(clamp(v*f,0,255))).join(",")+")"}
function render(canvas,model,angle,thumb=false,center=2.0,scaleAdj=1,anim="",t=0){
 const c=canvas.getContext("2d"),w=canvas.width,h=canvas.height;c.clearRect(0,0,w,h);
 const scale=(thumb?Math.min(w,h)*.43:Math.min(w,h)*.218)*scaleAdj;
 let bounce=anim==="dance"?Math.abs(Math.sin(t*4))*.21:0,bow=anim==="bow"?Math.sin(t*2)**2*.18:0;
 function transform(p){let r=rotate(p,angle);if(bow){const y=r[1]-1;r=[r[0],1+y*Math.cos(bow)-r[2]*Math.sin(bow),y*Math.sin(bow)+r[2]*Math.cos(bow)]}return [r[0],r[1]+bounce,r[2]]}
 function project(p){return [w/2+p[0]*scale,h/2-(p[1]-center)*scale+p[2]*scale*.10]}
 if(!thumb){c.beginPath();c.ellipse(w/2,h*.91,w*.23,h*.035,0,0,Math.PI*2);c.fillStyle="rgba(35,68,99,.16)";c.fill()}
 const fs=[];
 for(const f of model.faces){const p=f.p.map(transform),center3=transform(f.center),mid=mul(p.reduce(add,[0,0,0]),1/p.length);let n=norm(cross(sub(p[1],p[0]),sub(p[2],p[0])));if(dot(n,sub(mid,center3))<0)n=mul(n,-1);if(n[2]<-.025)continue;fs.push({p:p.map(project),z:mid[2]+mid[1]*.10,fill:color(f.color,.70+.31*Math.max(0,dot(n,light))+ .10*Math.max(0,n[1]))})}
 fs.sort((a,b)=>a.z-b.z);for(const f of fs){c.beginPath();c.moveTo(...f.p[0]);for(let i=1;i<f.p.length;i++)c.lineTo(...f.p[i]);c.closePath();c.fillStyle=f.fill;c.fill();c.strokeStyle=f.fill;c.lineWidth=.5;c.stroke()}
}
function thumbnail(canvas){const id=canvas.dataset.item,cat=canvas.dataset.category,m=mesh();item(m,id,cat,true);let center=cat==="Headwear"?3.35:cat==="Face"?2.9:cat==="Outfit"?1.5:cat==="Prop"?1.6:2.6;render(canvas,m,.28,true,center,cat==="Headwear"?.85:1.0)}
document.querySelectorAll(".item-thumb").forEach(thumbnail);
for(const canvas of document.querySelectorAll(".chibi-view")){
 let initial={};try{initial=JSON.parse(canvas.dataset.equipped||"{}")}catch{}let eq={...initial},angle=.12,drag=false,last=0,animation=canvas.dataset.animation||"",start=performance.now(),frame=0;
 const draw=()=>{let t=reduced?0:(performance.now()-start)/1000;render(canvas,avatar(eq,animation,t),angle,false,2.02,1,animation,t)};
 function update(){cancelAnimationFrame(frame);draw();if(animation&&!reduced){let prev=0;const loop=ts=>{if(ts-prev>=42){prev=ts;draw()}frame=requestAnimationFrame(loop)};frame=requestAnimationFrame(loop)}}
 if(canvas.dataset.rotate==="1"){canvas.style.cursor="grab";canvas.addEventListener("pointerdown",e=>{drag=true;last=e.clientX;canvas.setPointerCapture(e.pointerId)});canvas.addEventListener("pointermove",e=>{if(drag){angle+=(e.clientX-last)*.018;last=e.clientX;draw()}});canvas.addEventListener("pointerup",()=>drag=false);canvas.addEventListener("pointercancel",()=>drag=false)}
 for(const b of document.querySelectorAll(".item-preview"))b.addEventListener("click",()=>{const cat=b.dataset.category;if(cat==="Animation"){animation=b.dataset.item;start=performance.now()}else if(cat!=="Access")eq[cat]=b.dataset.item;const label=document.getElementById("preview-label");if(label)label.textContent="Trying on: "+b.dataset.name+" · Not purchased";update()});
 document.getElementById("reset-avatar")?.addEventListener("click",()=>{eq={...initial};animation="";const label=document.getElementById("preview-label");if(label)label.textContent="Your current outfit · Free try-on";update()});update();
}
})();
