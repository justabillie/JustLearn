/* JustLearn collectible avatar renderer. Smooth, lit 3D geometry with articulated poses.
   One shared WebGL context, on-demand 2D canvas output; no external scripts/assets. */
(()=>{
"use strict";
const TAU=Math.PI*2, reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
const surface=document.createElement("canvas");
let gl=null;
try{gl=surface.getContext("webgl",{alpha:true,antialias:true,premultipliedAlpha:false,preserveDrawingBuffer:true})}catch{}
const views=[...document.querySelectorAll(".chibi-view,.item-thumb,.hair-thumb")];
if(!views.length)return;
if(!gl){for(const c of views){const d=c.getContext("2d");d.fillStyle=getComputedStyle(c).color||"#486884";d.font="14px system-ui";d.textAlign="center";if(c.classList.contains("item-thumb"))d.fillText("3D unavailable",c.width/2,c.height/2);c.dataset.renderState="unavailable"}return}
function shader(type,src){const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s}
const p=gl.createProgram();
gl.attachShader(p,shader(gl.VERTEX_SHADER,"attribute vec3 aPos,aNormal;uniform mat4 uModel,uView,uNormalView;uniform vec3 uInvScale;varying vec3 n,v;void main(){vec4 q=uView*uModel*vec4(aPos,1.);gl_Position=q;n=normalize(mat3(uNormalView)*mat3(uModel)*(aNormal*uInvScale*uInvScale));v=normalize(vec3(q.x,q.y,1.));}"));
gl.attachShader(p,shader(gl.FRAGMENT_SHADER,"precision mediump float;varying vec3 n,v;uniform vec3 uColor;uniform float uShine;void main(){vec3 N=normalize(n);vec3 L=normalize(vec3(-.48,.74,.70));float d=max(0.,dot(N,L));float f=max(0.,dot(N,normalize(vec3(.7,.1,.6))));float rim=pow(1.-max(0.,N.z),2.);float spec=pow(max(0.,dot(N,normalize(L+vec3(0.,0.,1.)))),24.)*uShine;vec3 col=uColor*(.63+.36*d+.15*f)+vec3(.12,.17,.23)*rim*.27+vec3(spec*.23);gl_FragColor=vec4(clamp(col,0.,1.),1.);}"));
gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));
gl.useProgram(p);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.disable(gl.CULL_FACE);
const loc={};for(const n of ["aPos","aNormal"])loc[n]=gl.getAttribLocation(p,n);for(const n of ["uModel","uView","uNormalView","uInvScale","uColor","uShine"])loc[n]=gl.getUniformLocation(p,n);
const I=()=>[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
function mul(a,b){let r=Array(16).fill(0);for(let c=0;c<4;c++)for(let y=0;y<4;y++)for(let k=0;k<4;k++)r[c*4+y]+=a[k*4+y]*b[c*4+k];return r}
function T(x,y,z){let a=I();a[12]=x;a[13]=y;a[14]=z;return a}
function S(x,y,z){let a=I();a[0]=x;a[5]=y;a[10]=z;return a}
function RX(a){let c=Math.cos(a),s=Math.sin(a);return [1,0,0,0,0,c,s,0,0,-s,c,0,0,0,0,1]}
function RY(a){let c=Math.cos(a),s=Math.sin(a);return [c,0,-s,0,0,1,0,0,s,0,c,0,0,0,0,1]}
function RZ(a){let c=Math.cos(a),s=Math.sin(a);return [c,s,0,0,-s,c,0,0,0,0,1,0,0,0,0,1]}
function chain(...a){return a.reduce(mul,I())}
function normalize(x,y,z){let l=Math.hypot(x,y,z)||1;return [x/l,y/l,z/l]}
function rgb(h){let n=parseInt(h.slice(1),16);return [(n>>16&255)/255,(n>>8&255)/255,(n&255)/255]}
function mesh(fn,U=36,V=24){
 const arr=[];
 for(let i=0;i<V;i++)for(let j=0;j<U;j++){let a=fn(j/U,i/V),b=fn((j+1)/U,i/V),c=fn((j+1)/U,(i+1)/V),d=fn(j/U,(i+1)/V);for(let q of [a,b,c,a,c,d])arr.push(...q)}
 const buf=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(arr),gl.STATIC_DRAW);return {buf,count:arr.length/6};
}
function ellipsoid(u,v,power=1){let a=u*TAU,b=v*Math.PI,x=Math.sin(b)*Math.cos(a),y=Math.cos(b),z=Math.sin(b)*Math.sin(a);
 const pow=q=>Math.sign(q)*Math.pow(Math.abs(q),power);let xx=pow(x),yy=pow(y),zz=pow(z);
 const n=power===1?[x,y,z]:normalize(Math.sign(xx)*Math.pow(Math.abs(xx),2/power-1),Math.sign(yy)*Math.pow(Math.abs(yy),2/power-1),Math.sign(zz)*Math.pow(Math.abs(zz),2/power-1));return [xx,yy,zz,...n]}
const sphere=mesh((u,v)=>ellipsoid(u,v)),roundBox=mesh((u,v)=>ellipsoid(u,v,.30),32,20);
const torus=mesh((u,v)=>{let a=u*TAU,b=v*TAU,r=1+.115*Math.cos(b);return [r*Math.cos(a),r*Math.sin(a),.115*Math.sin(b),Math.cos(a)*Math.cos(b),Math.sin(a)*Math.cos(b),Math.sin(b)]},40,12);
const hairCap=mesh((u,v)=>{let a=u*TAU;let front=Math.sin(a);let limit=1.78-.68*Math.max(0,front)+.28*Math.max(0,-front);let b=v*limit;let x=Math.sin(b)*Math.cos(a),y=Math.cos(b),z=Math.sin(b)*Math.sin(a);return [x,y,z,x,y,z]},56,28);
function starMesh(){let a=[];let pts=[];for(let i=0;i<10;i++){let q=Math.PI/2+i*TAU/10,r=i%2?.44:1;pts.push([r*Math.cos(q),r*Math.sin(q)])}for(let i=0;i<10;i++){let j=(i+1)%10;for(let z of [-.13,.13]){let n=[0,0,Math.sign(z)];a.push(0,0,z,...n,...pts[i],z,...n,...pts[j],z,...n)}let n=normalize(pts[i][1]-pts[j][1],pts[j][0]-pts[i][0],0);for(let q of [[...pts[i],-.13],[...pts[j],-.13],[...pts[j],.13],[...pts[i],-.13],[...pts[j],.13],[...pts[i],.13]])a.push(...q,...n)}let buf=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(a),gl.STATIC_DRAW);return {buf,count:a.length/6}}
const star=starMesh();
let parts=[],parent=I();
function group(m,fn){let prev=parent;parent=mul(parent,m);fn();parent=prev}
function part(geo,color,x,y,z,rx,ry,rz,roll=0,yaw=0,pitch=0,shine=.35){parts.push({geo,color:rgb(color),m:chain(parent,T(x,y,z),RZ(roll),RY(yaw),RX(pitch),S(rx,ry,rz)),inv:[1/rx,1/ry,1/rz],shine})}
const ball=(...x)=>part(sphere,...x),box=(...x)=>part(roundBox,...x),ring=(...x)=>part(torus,...x),spark=(...x)=>part(star,...x);
const species={
 pet_kitten:["#efc99e","cat"],pet_corgi:["#ce935e","corgi"],pet_puppy:["#d8af78","puppy"],
 pet_bunny:["#e9e1f1","bunny"],pet_fox:["#dfe4ed","fox"],pet_dragon:["#b5a1df","dragon"],
 pet_spirit:["#f6d78b","spirit"],pet_panda:["#f3eee5","panda"],pet_hamster:["#d9ae87","hamster"],
 pet_penguin:["#3c4a63","penguin"],pet_redpanda:["#b9754c","redpanda"],pet_turtle:["#8eb99a","turtle"],
 pet_otter:["#9f8068","otter"],pet_fawn:["#be9870","fawn"]
};
function companion(id,gear,level,t,feed=false,food="pet_biscuit",play=0,growth=0,action=""){
 const [coat,k]=species[id]||species.pet_kitten,cream="#fff0dc",cat=k==="cat",dog=k==="corgi"||k==="puppy",fox=k==="fox"||k==="redpanda",bunny=k==="bunny",dragon=k==="dragon",spirit=k==="spirit",panda=k==="panda",hamster=k==="hamster",penguin=k==="penguin",turtle=k==="turtle",otter=k==="otter",fawn=k==="fawn";
 const a=Math.max(0,Math.min(1,Number(growth||0)/4)),size=.72+.36*a;
 const excited=feed||!!action,step=reduced?0:Math.sin(t*7),blink=!reduced&&t%4.8>4.58,nap=!reduced&&!excited&&play<.1&&t%24>20;
 const hop=reduced?0:(play||excited?(.08+(bunny?.13:.04))*Math.abs(step):bunny?.035*Math.abs(Math.sin(t*2)):.009*Math.sin(t*2));
 const h=.77+.08*a,w=.43-.045*a,ey=h+.035,ez=.405,ear=h+.28,eh=(bunny?.32:.17)+a*(bunny?.12:.065);
 group(chain(T(0,hop,0),S(size,size,size),RZ(reduced?0:nap?.13:excited?.08*Math.sin(t*6):.023*Math.sin(t*2))),()=>{
 if(spirit){
  spark(coat,0,.66,0,.43+.1*a,.49+.08*a,.34);ball("#fff3cf",0,.66,.18,.28,.30,.15);
  for(let s of [-1,1]){ball("#66505b",s*.11,.70,.325,.043,blink?.014:.058,.02);if(!blink)ball("#ffffff",s*.11-.01,.721,.344,.016,.017,.009)}
  ball("#9b686a",0,.59,.33,.035,.02,.014);
  if(a>.45)for(let i=0;i<3;i++)spark("#e8b65d",.46*Math.cos(t+i*TAU/3),.72+.36*Math.sin(t+i*TAU/3),.12,.08,.08,.07);
 }else{
  ball(coat,0,.31,0,.35+.06*a,.31+.07*a,.29+.08*a);
  ball(cream,0,.30,.245,.23+.04*a,.22+.035*a,.095);
  if(turtle){ball("#668d71",0,.42,-.12,.40+.09*a,.31,.36);for(let s of [-1,1])ball("#a7bb7e",s*.20,.48,-.34,.13,.13,.055)}
  for(const s of [-1,1]){
   let stride=(play||excited)?step*s*.12:0;
   if(penguin){ball("#e4ad61",s*.19,.07,.16+stride,.15,.07,.22);ball(coat,s*.36,.41,.02,.12,.25,.10,s*(.35+.20*step))}
   else {ball(panda?"#45434a":coat,s*.22,.13+.025*a,.14+stride,.13+.01*a,.12+.035*a,.14);ball(cream,s*.22,.10,.25+stride,.105,.075,.08);if(!turtle)ball(panda?"#45434a":coat,s*.33,.35+.025*a,.11,.105,.19+.035*a,.12,s*.23)}
   if(dragon)group(chain(T(s*.36,.47,-.14),RZ(s*(.24+.35*Math.sin(t*5)))),()=>{ball("#9a83c9",s*.15,.08,0,.26+.12*a,.25+.07*a,.075,s*.45);ball("#d9c5ed",s*.12,.03,.065,.16+.08*a,.18,.03,s*.4)});
  }
  if(!bunny&&!penguin&&!panda&&!hamster&&!turtle)group(chain(T(.30,.28,-.17),RZ(.44+(dog?.72:.25)*Math.sin(t*(dog?6:2)))),()=>{
   const length=(fox?.36:otter?.38:cat?.31:dragon?.35:.22)+.15*a;ball(coat,.12,length*.63,-.03,fox?.18:.105,length,.11,-.36);ball(cream,.22,length*1.24,-.03,fox?.12:.075,.10,.09,-.36);
  });else if(bunny)ball(coat,0,.24,-.31,.12,.12,.14);
  group(chain(T(0,h,.105),RZ(reduced?0:nap?.16:excited?.12*Math.sin(t*4):.045*Math.sin(t*1.5)),RX(feed?.14*Math.sin(t*9):0),T(0,-h,-.105)),()=>{
   ball(coat,0,h,.105,w,.37-.02*a,.335+.01*a);
   if(penguin)ball(cream,0,h-.02,.335,.32,.26,.105);
   if(!penguin&&!turtle)for(const s of [-1,1]){
    let floppy=k==="puppy",round=panda||hamster||otter;
    group(chain(T(s*(round?.29:.30),ear,.025),RZ(s*(floppy?-.65:round?-.15:-.23)+.055*Math.sin(t*3+s))),()=>{
     ball(panda?"#45434a":coat,0,floppy?-.08:.05,0,round?.15:.135+.03*a,round?.14:floppy?.20:eh,.115);
     ball("#e6b0b1",0,floppy?-.08:.065,.09,round?.08:.08,round?.08:eh*.55,.035);
    });
    if(fawn&&a>.35){ball("#8b6a4c",s*.19,ear+.14,.02,.035,.16*a+.04,.04,s*.24);ball("#8b6a4c",s*.23,ear+.22,.01,.033,.075,.035,s*.5)}
    if(dragon)ball("#e7ca93",s*.21,ear+.10,.05,.075,.12+.10*a,.07,s*.22);
   }
   if(cat||dog||fox||otter||hamster||fawn)for(const s of [-1,1])ball(cream,s*.095,h-.125,.37,.13,.095,.08);
   if(panda)for(const s of [-1,1])ball("#45434a",s*.16,ey,.386,.15,.15,.057,s*.23);
   if(fox&&a>.30)for(const s of [-1,1])ball(cream,s*.27,h-.065,.27,.17,.105,.11,s*.40);
   if(fawn)for(const s of [-1,1])for(let q=0;q<3;q++)ball(cream,s*(.25+.025*q),h+.14+.045*q,.32-.025*q,.029,.025,.016);
   if((cat||fox||dog)&&a>.5)for(const s of [-1,1])ball(coat,s*.33,h-.11,.18,.14,.13,.12,s*.4);
   for(const s of [-1,1]){
    ball("#4d3d47",s*.155,ey,ez,.063,blink||nap?.018:.083-.012*a,.034,0,0,0,.65);
    if(!blink&&!nap){ball("#fffaf1",s*.155-.018,ey+.030,ez+.029,.021,.024,.012);ball("#ce9b73",s*.155+.013,ey-.033,ez+.025,.018,.012,.011)}
    ball("#e5adac",s*.25,h-.10,.357,.064,.022,.023);
    if(cat&&a>.3)for(let q=0;q<2;q++)ball("#aa8b73",s*.29,h-.14-q*.035,.36,.074,.009,.010,s*(.12+q*.16));
   }
   if(penguin)ball("#e5b064",0,h-.105,.43,.077,.042,.07);
   else {ball("#72535a",0,h-.10,.444,.052,.034,.026);ball("#9a666f",0,h-.18,.416,.044,feed?.04:.014,.015)}
  });
 }
 if(gear==="pet_ribbon"){for(const s of [-1,1])ball("#d787ad",s*.12,.40,.34,.13,.075,.055,s*.35);ball("#f1b6ce",0,.40,.39,.06,.06,.035)}
 if(gear==="pet_halo")group(chain(T(0,bunny?1.60+.13*a:1.35+.14*a,0),RX(1.57)),()=>ring("#ebc16e",0,0,0,.32,.32,.27));
 if(gear==="pet_scarf"){ball("#76b8ad",0,.45,.17,.33,.085,.25);box("#8ed3c6",.19,.30,.30,.085,.16,.04,.3)}
 if(gear==="pet_wings")for(let s of [-1,1])ball("#e0eef8",s*.40,.48,-.16,.22,.29,.08,s*(.35+.22*Math.sin(t*4)));
 if(feed){const bite=Math.max(0,1-t/2.4);if(bite>.02)group(chain(T(0,.55,.63),S(.26*bite,.26*bite,.26*bite)),()=>foodModel(food))}
 if(excited||level>=4&&play>.7)for(let q=0;q<3;q++)spark("#efca78",.47*Math.cos(t*2+q*2),1.42+.12*Math.sin(t*4+q),.2,.055,.055,.06);
 });
}
function foodModel(id){if(id==="fish_snack"){ball("#78acc7",0,0,0,.39,.20,.10);ball("#6190b1",.40,0,0,.18,.24,.07);ball("#314b6b",-.23,.04,.09,.035,.035,.02)}else if(id==="berry_treat"){for(let i=0;i<4;i++)ball("#b86d9e",(i%2-.5)*.25,(Math.floor(i/2)-.5)*.22,0,.18,.18,.15);ball("#79a481",0,.26,0,.13,.07,.08,.4)}else if(id==="star_fruit"){spark("#edc36b",0,0,0,.48,.50,.6);ball("#92aa6e",0,.43,0,.10,.16,.12,.4)}else{box("#c58d60",0,0,0,.42,.25,.12);for(let s of [-1,1])for(let y of [-.16,.16])ball("#d9a779",s*.40,y,0,.19,.18,.12);for(let x of [-.18,0,.18])ball("#9b6346",x,0,.12,.035,.035,.018)}}
function model(eq,anim="",time=0,active=false){
 parts=[];parent=I();const t=reduced?0:time,pets=eq.pets||[],n=pets.length;
 if(!n){ball("#8aafcf",0,.55,0,.35,.26,.10);for(const [x,y] of [[-.34,.94],[-.12,1.07],[.12,1.07],[.34,.94]])ball("#8aafcf",x,y,0,.11,.15,.09);return parts}
 const play=n>1&&!reduced?Math.pow(Math.max(0,Math.sin(t*.44)),4):0,cols=Math.ceil(Math.sqrt(n)),rows=Math.ceil(n/cols);
 pets.forEach((p,i)=>{
  const row=Math.floor(i/cols),col=i%cols,count=Math.min(cols,n-row*cols);
  const bx=(col-(count-1)/2)*1.23,bz=(row-(rows-1)/2)*.94,phase=t*1.7+i*2.13,walk=reduced?0:Math.sin(phase)*.13;
  const floating=p.id==="pet_dragon"||p.id==="pet_spirit";
  const feeding=active&&(anim==="feed"&&i===0||anim.startsWith("feed:"+p.id+":")),action=active&&!anim.startsWith("feed")?anim:"";
  group(chain(T(bx*(1-.20*play)+walk,floating?.28+.07*Math.sin(t*2+i):0,bz+.14*Math.cos(phase)*play),RY((col-(count-1)/2)*-.25*play+(action==="dance"?.36*Math.sin(t*5):.08*Math.sin(phase)))),()=>companion(p.id,p.gear,Number(p.level||1),feeding?t:t+i*.45,feeding,anim.split(":")[2]||"pet_biscuit",play,Number(p.growth||0),action));
 });
 if(eq.Effect)for(let i=0;i<6;i++){const a=i*TAU/6+t*.65;spark(eq.Effect==="fireflies"?"#f4d48b":"#b1c9ed",.7*Math.cos(a),1.25+.2*Math.sin(a*2),.65*Math.sin(a),.055,.055,.06)}
 return parts;
}
function standalone(id,cat,growth=0,level=1,gear=null){parts=[];parent=I();if(cat==="Pet")companion(id,gear,level,0,false,"pet_biscuit",0,growth);else if(cat==="Food")foodModel(id);else if(cat==="PetGear")companion("pet_kitten",id,1,0);else spark("#e5bd77",0,.5,0,.45,.45,.4);return parts}
function fitParts(arr,yaw,pitch,aspect){
 let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity;const rot=chain(RX(pitch),RY(yaw));
 for(const o of arr){const m=mul(rot,o.m),rx=Math.abs(m[0])+Math.abs(m[4])+Math.abs(m[8]),ry=Math.abs(m[1])+Math.abs(m[5])+Math.abs(m[9]);x0=Math.min(x0,m[12]-rx);x1=Math.max(x1,m[12]+rx);y0=Math.min(y0,m[13]-ry);y1=Math.max(y1,m[13]+ry)}
 return {center:(y0+y1)/2,extent:Math.max((y1-y0)/2,Math.max(Math.abs(x0),Math.abs(x1))/aspect)*1.16};
}
function draw(canvas,arr,yaw,pitch,center,extent,shadow=false,fit=false){
 let w=canvas.width,h=canvas.height;if(surface.width!==w||surface.height!==h){surface.width=w;surface.height=h}gl.viewport(0,0,w,h);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.useProgram(p);
 const aspect=w/h;
 const fitted=fit&&arr.length?fitParts(arr,yaw,pitch,aspect):null;const view=fitted?chain(S(1/(fitted.extent*aspect),1/fitted.extent,-.09),T(0,-fitted.center,0),RX(pitch),RY(yaw)):chain(S(1/(extent*aspect),1/extent,-.09),RX(pitch),RY(yaw),T(0,-center,0));
 gl.uniformMatrix4fv(loc.uView,false,new Float32Array(view));gl.uniformMatrix4fv(loc.uNormalView,false,new Float32Array(chain(RX(pitch),RY(yaw))));
 for(const o of arr){gl.bindBuffer(gl.ARRAY_BUFFER,o.geo.buf);gl.enableVertexAttribArray(loc.aPos);gl.vertexAttribPointer(loc.aPos,3,gl.FLOAT,false,24,0);gl.enableVertexAttribArray(loc.aNormal);gl.vertexAttribPointer(loc.aNormal,3,gl.FLOAT,false,24,12);gl.uniformMatrix4fv(loc.uModel,false,new Float32Array(o.m));gl.uniform3fv(loc.uInvScale,o.inv);gl.uniform3fv(loc.uColor,o.color);gl.uniform1f(loc.uShine,o.shine);gl.drawArrays(gl.TRIANGLES,0,o.geo.count)}
 const c=canvas.getContext("2d");c.clearRect(0,0,w,h);if(shadow){c.save();c.translate(w/2,h*.935);c.scale(1,.20);let grad=c.createRadialGradient(0,0,0,0,0,w*.25);grad.addColorStop(0,"rgba(36,60,87,.27)");grad.addColorStop(1,"rgba(36,60,87,0)");c.fillStyle=grad;c.fillRect(-w*.25,-w*.25,w*.5,w*.5);c.restore()}c.drawImage(surface,0,0);canvas.dataset.renderState="ready"
}
for(const canvas of document.querySelectorAll(".item-thumb")){
 let id=canvas.dataset.item,cat=canvas.dataset.category;let center=cat==="Headwear"?3.45:cat==="Face"?2.75:cat==="Outfit"?1.34:cat==="Prop"? .14:0;let extent=cat==="Headwear"?1.42:cat==="Face"?.94:cat==="Outfit"?1.10:cat==="Prop"?.80:1.0;
 let saved={};try{saved=JSON.parse(canvas.dataset.saved||document.querySelector("#avatar-stage .chibi-view")?.dataset.equipped||"{}")}catch{}
 if(canvas.dataset.solo!=="1"&&(cat==="Animation"||cat==="Pet"||cat==="PetGear"||cat==="Effect"||cat==="Access"||(cat==="Food"&&saved.pets?.length))){
   const sample={...saved,pets:(saved.pets||[]).map(p=>({...p}))};if(!sample.pets.length&&cat!=="Pet")sample.pets.push({id:"pet_kitten",level:1,gear:null,growth:0});if(cat==="Pet"&&!sample.pets.some(p=>p.id===id)){sample.pets.push({id,level:1,gear:null})}else if(cat==="PetGear"){if(!sample.pets.length)sample.pets.push({id:"pet_kitten",level:1,gear:null});sample.pets[0].gear=id}if(cat==="Effect")sample.Effect=id;const motion=cat==="Animation"?id:cat==="Food"?"feed:"+sample.pets[0].id+":"+id:"";
   draw(canvas,model(sample,motion,1.0,true),.10,.02,2.1,3.05,true,true);
   if(!reduced&&"IntersectionObserver" in window){let raf=0,last=0,visible=false,start=0;const tick=t=>{if(!visible)return;if(t-last>105){last=t;draw(canvas,model(sample,motion,((t-start)/1000)%3.8,true),cat==="Access"?((t-start)/1000)*.7:.10,.02,2.1,3.05,true,true)}raf=requestAnimationFrame(tick)};new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;cancelAnimationFrame(raf);if(visible){start=performance.now();raf=requestAnimationFrame(tick)}}).observe(canvas)}
 }else draw(canvas,standalone(id,cat,Number(canvas.dataset.growth||0),Number(canvas.dataset.level||1),canvas.dataset.gear||null),cat==="Face"?.06:.28,.10,center,extent,false,true)
}
for(const canvas of document.querySelectorAll(".hair-thumb")){let saved={};try{saved=JSON.parse(document.querySelector(".studio-stage .chibi-view")?.dataset.equipped||"{}")}catch{}draw(canvas,model({...saved,appearance:{...saved.appearance,hair:canvas.dataset.hair}}),.16,.04,2.94,1.22,false)}
for(const canvas of document.querySelectorAll(".chibi-view")){
 let initial={};try{initial=JSON.parse(canvas.dataset.equipped||"{}")}catch{}
 let eq={...initial,pets:[...(initial.pets||[])]},selected=new Map(Object.entries(initial).filter(([key])=>key!=="appearance"&&key!=="pets")),yaw=.10,pitch=.055,anim=canvas.dataset.animation||"",start=performance.now(),raf=0,drag=false,lx=0,ly=0,visible=true,showOriginal=false,prev=0;
 const canRotate=canvas.dataset.rotate==="1",preview=canvas.dataset.preview==="1",portrait=canvas.dataset.portrait==="1";
 function render(t=performance.now()){let sec=(t-start)/1000;const current=showOriginal?initial:eq;let motion=showOriginal?(initial.Animation||""):anim;const periodic=!preview&&motion!=="petplay"&&motion&&!motion.startsWith("feed");let phase=periodic?sec%8:sec;let run=!!motion&&phase<3.8;const h=Number(current.appearance?.height||100)/100;const display=portrait?{...current,pets:(current.pets||[]).slice(0,1),Effect:null}:current;const multi=(display.pets||[]).length>1;draw(canvas,model(display,run?motion:"",run?phase:sec,run),yaw,pitch,.85,1.15,!portrait,multi)}
 function loop(t){if(visible&&t-prev>75){render(t);prev=t}if(visible&&!reduced&&!portrait&&!document.hidden)raf=requestAnimationFrame(loop);else raf=0}
 function update(){cancelAnimationFrame(raf);render();if(!reduced&&visible&&!portrait&&!document.hidden)raf=requestAnimationFrame(loop)}
 if(canRotate){canvas.classList.add("rotatable");canvas.addEventListener("pointerdown",e=>{drag=true;lx=e.clientX;ly=e.clientY;canvas.setPointerCapture(e.pointerId)});canvas.addEventListener("pointermove",e=>{if(!drag)return;yaw+=(e.clientX-lx)*.014;pitch=Math.max(-.32,Math.min(.32,pitch+(e.clientY-ly)*.007));lx=e.clientX;ly=e.clientY;render()});for(const e of ["pointerup","pointercancel"])canvas.addEventListener(e,()=>drag=false);canvas.tabIndex=0;canvas.addEventListener("keydown",e=>{if(["ArrowLeft","ArrowRight"].includes(e.key)){e.preventDefault();yaw+=e.key==="ArrowLeft"?-.25:.25;render()}})}
 const form=document.getElementById("appearance-form");
 if(form){let pending=0;const apply=()=>{const fd=new FormData(form);eq.appearance={gender:fd.get("gender"),skin:fd.get("skin"),hair:fd.get("hair"),hair_color:fd.get("hair_color"),height:Number(fd.get("height")),body:Number(fd.get("body")),eye_color:fd.get("eye_color"),eye_shape:fd.get("eye_shape"),face:fd.get("face"),basic_outfit:fd.get("basic_outfit")};for(const key of ["height","body"])document.getElementById(key+"-value").textContent=eq.appearance[key]+"%";cancelAnimationFrame(pending);pending=requestAnimationFrame(update)};form.addEventListener("input",apply);document.getElementById("appearance-reset")?.addEventListener("click",()=>{form.reset();apply()})}
 if(preview){
 for(const button of document.querySelectorAll(".item-preview"))button.addEventListener("click",()=>{
 const cat=button.dataset.category,id=button.dataset.item;showOriginal=false;const repeat=cat==="Pet"?eq.pets.some(p=>p.id===id):selected.get(cat)===id;start=performance.now();
 if(cat==="Pet"){eq.pets=repeat?eq.pets.filter(p=>p.id!==id):[...eq.pets,(initial.pets||[]).find(p=>p.id===id)||{id,level:1,gear:null}];anim=""}
 else if(cat==="PetGear"){if(repeat)selected.delete(cat);else selected.set(cat,id);if(!eq.pets.length)eq.pets=[{id:"pet_kitten",level:1,growth:0,gear:null}];eq.pets=eq.pets.map((p,i)=>i===0?{...p,gear:repeat?null:id}:p)}
 else if(repeat){selected.delete(cat);if(cat==="Animation"){anim="";delete eq.Animation}else if(cat==="Food")anim="";else if(cat!=="Access")delete eq[cat]}
 else {selected.set(cat,id);if(cat==="Animation"){if(!eq.pets.length)eq.pets=[{id:"pet_kitten",level:1,growth:0,gear:null}];anim=id;eq.Animation=id}else if(cat==="Food"){if(!eq.pets.length)eq.pets=[{id:"pet_kitten",level:1,growth:0,gear:null}];anim="feed:"+eq.pets[0].id+":"+id}else if(cat!=="Access"){eq[cat]=id;anim=""}else{anim="";yaw+=.6}}
 for(const b of document.querySelectorAll(".item-preview")){const active=b.dataset.category==="Pet"?eq.pets.some(p=>p.id===b.dataset.item):selected.get(b.dataset.category)===b.dataset.item;b.setAttribute("aria-pressed",String(active));b.closest(".shop-item")?.classList.toggle("is-selected",active)}
 const title=document.getElementById("preview-label");if(title)title.textContent=repeat?"Removed from preview":"Trying on · "+button.dataset.name;
 const action=document.getElementById("shop-action"),item=button.closest(".shop-item");
 if(action&&item){const form=item.querySelector(".item-action-form"),submit=form?.querySelector("button");action.onclick=null;action.disabled=true;
 if(submit&&item.dataset.owned==="1"&&cat==="PetGear"){action.disabled=false;action.textContent="Manage pet gear";action.onclick=()=>form.requestSubmit(submit)}
 else if(submit&&item.dataset.owned==="1"){const before=cat==="Pet"?(initial.pets||[]).some(p=>p.id===id):initial[cat]===id;const after=cat==="Pet"?eq.pets.some(p=>p.id===id):eq[cat]===id;const remove=before&&!after;const equip=after&&!before; if(remove||equip){submit.value=remove?"remove":"equip";action.disabled=false;action.textContent=remove?"Let rest":"Show companion";action.onclick=()=>form.requestSubmit(submit)}else action.textContent="No change to save"}
 else if(submit&&!repeat){action.disabled=submit.disabled;action.textContent=submit.disabled?"Not enough XP":"Buy · "+item.dataset.price+" XP";action.onclick=()=>form.requestSubmit(submit)}
 else action.textContent=repeat?"Select an item":"Pass active"}

 const compare=document.getElementById("compare-avatar");if(compare)compare.textContent="Compare";update()
 });
 document.getElementById("reset-avatar")?.addEventListener("click",()=>{eq={...initial,pets:[...(initial.pets||[])]};selected=new Map(Object.entries(initial).filter(([key])=>key!=="appearance"&&key!=="pets"));document.querySelectorAll(".item-preview").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.category==="Pet"?eq.pets.some(p=>p.id===b.dataset.item):selected.get(b.dataset.category)===b.dataset.item)));const action=document.getElementById("shop-action");if(action){action.disabled=true;action.textContent="Select an item";action.onclick=null}showOriginal=false;anim="";yaw=.10;pitch=.055;document.querySelectorAll(".shop-item").forEach(e=>e.classList.remove("is-selected"));document.getElementById("preview-label").textContent="Your current look";document.getElementById("compare-avatar").textContent="Compare";update()});
 document.getElementById("compare-avatar")?.addEventListener("click",e=>{showOriginal=!showOriginal;e.currentTarget.textContent=showOriginal?"Show try-on":"Compare";update()});
 }
 if(!preview&&!portrait)canvas.addEventListener("click",()=>{anim="petplay";start=performance.now();update()});
 canvas.closest(".avatar-panel")?.querySelector("[data-replay]")?.addEventListener("click",()=>{anim=canvas.dataset.animation||eq.Animation||"wave";start=performance.now();update()});
 if("IntersectionObserver" in window)new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;if(visible)update();else{cancelAnimationFrame(raf);raf=0}}).observe(canvas);
 document.addEventListener("visibilitychange",()=>{if(!document.hidden&&visible)update();else cancelAnimationFrame(raf)});
 update();
}
})();
