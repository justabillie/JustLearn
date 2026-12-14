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
let skin="#f4c9af",skinShade="#e6ab98",hair="#34435c",hairLight="#43546d";const dark="#263954",shoe="#304862";
const SKIN={porcelain:"#f9dfce",fair:"#f1c6a8",peach:"#e8ad89",tan:"#c58e65",brown:"#986345",deep:"#67432f"},HAIR={black:"#292d39",navy:"#354864",brown:"#694637",chestnut:"#925c43",blonde:"#d5ae6c",silver:"#aab8c8",pink:"#bf819f",blue:"#4877ac"};
function tint(hex,f){return "#"+rgb(hex).map(c=>Math.round(Math.max(0,Math.min(1,c*f))*255).toString(16).padStart(2,"0")).join("")}
function styleHair(style){
 if(style==="bald")return;
 if(style==="buzz"){part(hairCap,hair,0,2.80,-.035,.925,.91,.825,0,0,0,.2);return}
 part(hairCap,hair,0,2.80,-.035,.98,1.03,.90,0,0,0,.48);
 if(style==="long"||style==="bob"){let long=style==="long";ball(hair,0,long?2.02:2.52,-.46,.91,long?.99:.56,.56);for(const s of [-1,1])ball(hair,s*.81,long?2.09:2.53,.09,.23,long?.78:.48,.32,s*.08)}
 if(style==="ponytail"){ball(hair,0,2.84,-.88,.40,.30,.33);ball(hairLight,0,2.25,-.98,.29,.78,.31,.14);ball("#88afd4",0,2.71,-1.0,.30,.095,.28)}
 if(style==="bun"){ball(hair,0,3.71,-.48,.51,.42,.49);ball(hairLight,-.09,3.83,-.46,.29,.29,.30)}
 if(style==="curly"){for(let i=0;i<13;i++){let a=i*TAU/13;ball(i%3===0?hairLight:hair,.79*Math.cos(a),3.28+.10*Math.sin(i),.66*Math.sin(a),.29,.34,.30)}for(let x of [-.47,0,.47])ball(hairLight,x,3.60,.18,.34,.31,.34);return}
 if(style==="spiky"){for(let i=0;i<7;i++){let x=(i-3)*.23;ball(i%2?hair:hairLight,x,3.53-.12*Math.abs(i-3),.26,.22,.48,.25,-.20+(i-3)*.17)}return}
 for(const h of [[-.66,3.27,.53,.28,.49,.34,-.65],[-.34,3.42,.67,.34,.39,.29,-.75],[.02,3.52,.67,.34,.32,.28,-.90],[.40,3.42,.62,.32,.43,.31,.50],[.70,3.20,.47,.27,.44,.35,.20]])ball(hairLight,...h,0,0,.45);
 ball(hair,-.79,2.91,.23,.19,.47,.29,-.14);ball(hair,.78,2.95,.21,.18,.45,.29,.14);
}
function headwear(id){
 if(id==="cat_ears"){for(const s of [-1,1]){ball("#343d62",s*.66,3.78,.02,.27,.43,.20,s*-.28);ball("#dca0bc",s*.66,3.85,.18,.15,.25,.06,s*-.28)}}
 if(id==="bunny_hood"){for(const s of [-1,1]){ball("#e7e3ed",s*.39,4.05,-.04,.19,.56,.19,s*-.18);ball("#e2a5c4",s*.39,4.08,.10,.105,.41,.05,s*-.18)}}
 if(id==="flower_crown"){for(let i=0;i<9;i++){let a=i*TAU/9,x=.86*Math.cos(a),z=.72*Math.sin(a);ball("#739985",x,3.48,z,.18,.10,.17);for(let k=0;k<5;k++){let q=k*TAU/5;ball("#f4bed2",x+.11*Math.cos(q),3.58+.07*Math.sin(q),z+.09*Math.sin(q),.095,.105,.095)}ball("#f4d58c",x,3.61,z,.075,.075,.075)}}

 if(id==="beret"){ball("#406fa3",0,3.69,0,1.03,.16,.87);ball("#80b0dd",-.10,3.83,-.025,.99,.26,.81,-.09);ball("#3d70a7",-.19,4.04,0,.085,.12,.075,-.2);spark("#e4c582",.40,3.76,.75,.12,.12,.14)}
 if(id==="headphones"){for(let i=0;i<=16;i++){let a=i*Math.PI/16;ball("#9fbedb",.98*Math.cos(a),2.90+.99*Math.sin(a),-.04,.105,.11,.14,0,0,0,.65)}for(const sign of [-1,1]){ball("#2d5787",sign*1.0,2.84,0,.20,.36,.35);ball("#7fb3de",sign*1.11,2.84,0,.14,.29,.29,0,0,0,.7);ball("#d6e9f5",sign*.92,2.84,0,.09,.30,.31)}}
 if(id==="crown"){box("#bf8940",0,3.68,0,.83,.18,.66);box("#f2cb73",0,3.77,0,.86,.14,.68);for(let x of [-.61,0,.61]){ball("#edbd63",x,3.98,.06,.14,.27,.16);spark("#f9db85",x,4.03,.64,.23,.23,.38);ball("#82b8e4",x,3.75,.68,.075,.08,.035)}}
}
function facewear(id){if(!id)return;for(const x of [-.36,.36]){
 if(id==="glasses"){ring("#62778e",x,2.74,.96,.275,.29,.28);ball("#b8c9d7",x>0?x+.26:x-.26,2.76,.91,.045,.046,.06)}
 else if(id==="star_glasses"){spark("#e4b457",x,2.74,1.0,.31,.31,.26);spark("#b6def4",x,2.74,1.045,.21,.21,.10)}
 }box("#71849b",0,2.77,.96,.115,.034,.035)}
function bodyStyle(id){if(id==="hoodie")return ["#87b6e3","#6b9ac7","#e1edf8"];if(id==="cream")return ["#e8d6be","#cbb79c","#fff5e3"];if(id==="mint")return ["#9bc5b6","#77a79a","#e1f2e9"];if(id==="lilac")return ["#b6a4d8","#9582bd","#eee6fa"];return id==="kimono"?["#d79caf","#b96788","#f3d695"]:id==="uniform"?["#354f77","#263b5c","#f1e8da"]:id==="sweater"?["#80add5","#628fbe","#e8f3fc"]:["#ecedf1","#ccd7e5","#a0b8d6"]}
function torso(id){let [c,d,trim]=bodyStyle(id);ball(c,0,1.39,0,.62,.63,.43);box(d,0,.96,.0,.48,.16,.34);if(id==="kimono"){box("#e6bf78",0,1.26,.38,.57,.16,.13);box("#f6e5dc",-.14,1.68,.39,.085,.39,.065,-.55);box("#fff0e4",.12,1.72,.40,.07,.32,.055,.62);spark("#f7dce7",.35,1.48,.43,.12,.12,.12);spark("#f7dce7",-.35,1.06,.39,.09,.09,.10)}else if(id==="uniform"){box("#f5f5ef",0,1.73,.37,.25,.33,.085);box("#b47682",-.10,1.73,.48,.13,.085,.07,.35);box("#b47682",.10,1.73,.48,.13,.085,.07,-.35);box("#c49b72",0,1.72,.52,.06,.075,.055);for(let y of [1.28,1.11])ball("#c7b18b",.14,y,.40,.035,.035,.024)}else{ball(trim,0,1.87,.12,.34,.19,.27);if(id==="hoodie"){ball(c,0,1.82,-.22,.42,.30,.25);box(d,0,1.20,.40,.28,.13,.045);for(let s of [-1,1])box(trim,s*.10,1.65,.43,.018,.18,.017,s*.09)}else if(id==="sweater"){for(let x of [-.27,0,.27])box("#a4c7e7",x,1.37,.39,.02,.27,.025)}else{box("#86a5cb",.20,1.42,.39,.12,.15,.045)}}}
function arm(sign,id,upper=0,elbow=0,held=false){let [c,d,trim]=bodyStyle(id);
 group(chain(T(sign*.48,1.75,0),RZ(upper)),()=>{
 ball(c,sign*.10,-.16,0,.24,.36,.25,sign*.10);group(chain(T(sign*.18,-.36,0),RZ(elbow)),()=>{ball(c,0,-.10,0,.20,.28,.21);box(trim,0,-.31,.015,.165,.08,.17);ball(skin,0,-.44,.045,.15,.18,.15);ball(skin,-sign*.105,-.41,.12,.07,.10,.075);if(held)prop(held,sign)});
 })}
function prop(id,sign=1,isolated=false){
 const draw=()=>{
 if(id==="moon_staff"){box("#536baf",0,.20,.10,.045,.52,.045,-.13);for(let i=0;i<16;i++){let a=(-.8+i/15*4.5);ball("#efcc83",.10+.22*Math.cos(a),.75+.22*Math.sin(a),.12,.072,.072,.072)}spark("#f8e7bd",.15,.76,.20,.11,.11,.11)}
 if(id==="plush"){ball("#ede9e4",0,-.06,.20,.25,.29,.19);ball("#f3f1ec",0,.24,.23,.28,.24,.20);for(const s of [-1,1]){ball("#373a49",s*.21,.40,.20,.10,.10,.08);ball("#373a49",s*.11,.26,.40,.07,.10,.035,s*.2);ball("#fff",s*.10,.28,.43,.019,.025,.012);ball("#383946",s*.20,-.13,.24,.08,.15,.09)}ball("#353743",0,.18,.43,.043,.028,.022)}
 if(id==="book"){box("#356ea7",0,-.03,.17,.29,.35,.075,-.10);box("#f8f2e6",0,-.03,.11,.25,.32,.066,-.10);box("#6196c8",0,-.03,.24,.275,.34,.025,-.10);box("#d7e7f2",0,.10,.275,.15,.025,.012,-.10);box("#d7e7f2",0,.02,.275,.10,.016,.012,-.10)}
 if(id==="wand"){box("#729ec8",0,.19,.12,.055,.47,.055,-.16);spark("#f3ca73",.10,.69,.12,.27,.27,.32);spark("#fce4a0",.10,.69,.17,.14,.14,.14)}
 if(id==="bag"){box("#bd8e67",0,-.07,.14,.33,.32,.19);box("#ddaf83",0,.04,.30,.30,.13,.055);box("#edcf8d",0,-.06,.36,.065,.06,.03);ring("#8c694d",0,.22,.11,.19,.13,.09)}
 };if(isolated)group(T(0,0,0),draw);else group(T(sign*.11,-.42,.15),draw)
}
function companion(id,gear,level,t,feed=false,food="pet_biscuit",play=0){
 const dragon=id==="pet_dragon",spirit=id==="pet_spirit",bunny=id==="pet_bunny",dog=id==="pet_corgi",fox=id==="pet_fox";
 const coat=dragon?"#b6a2e4":spirit?"#f8d996":bunny?"#eee7f4":dog?"#cc9660":fox?"#e4e6ed":"#f3d6b0",dark=dragon?"#7467ad":"#6b4c5b";
 let hop=feed?.08*Math.abs(Math.sin(t*12)):level>=4?.19*Math.abs(Math.sin(t*4)):level>=2?.10*Math.abs(Math.sin(t*3)):.025*Math.sin(t*2);hop+=play*(bunny?.22:dog?.15:.08)*Math.abs(Math.sin(t*5));
 group(chain(T(0,hop,0),RZ(feed?.12*Math.sin(t*11):0)),()=>{
 if(spirit){spark(coat,0,.65,0,.43,.48,.35);ball("#fff2c7",0,.65,.15,.27,.31,.16)}
 else{
 ball(coat,0,.30,0,.37,.30,.31);ball(coat,0,.70,.10,.45,.40,.35);
 for(const s of [-1,1]){
  ball(coat,s*.32,bunny?1.13:.98,.03,bunny?.12:.16,bunny?.35:.20,.13,s*-.25);
  ball("#df9fbc",s*.32,bunny?1.14:1.0,.14,.075,bunny?.23:.105,.045,s*-.25);
  ball(coat,s*.23,.12,.21,.14,.12,.15);
  if(dragon)ball("#a48bd8",s*.43,.43,-.13,.24,.31,.09,s*.45*Math.sin(t*5));
 }
 if(!bunny)group(chain(T(.34,.30,-.13),RZ(.6+(dog?.65:.30)*Math.sin(t*(dog?7:3)))),()=>ball(coat,.18,.20,-.02,fox?.23:.12,fox?.49:.32,fox?.20:.12,-.4));if(dog||fox){ball("#fff2dd",0,.31,.25,.25,.25,.13);ball("#fff2dd",0,.60,.36,.21,.16,.12)}
 }
 for(const s of [-1,1]){ball(dark,s*.16,.72,.395,.073,.092,.033);ball("#ffffff",s*.16-.02,.75,.425,.025,.028,.014);ball("#e3a6a3",s*.26,.59,.35,.08,.036,.03)}
 ball("#a76d78",0,.58,.423,.045,feed?.065:.026,.021);
 if(gear==="pet_ribbon"){for(const s of [-1,1])ball("#d787ad",s*.12,.32,.33,.15,.085,.055,s*.35);ball("#f1b6ce",0,.32,.39,.07,.07,.035)}
 if(gear==="pet_halo")group(chain(T(0,bunny?1.6:1.24,0),RX(1.57)),()=>ring("#ebc16e",0,0,0,.34,.34,.27));
 if(gear==="pet_scarf"){ball("#76b8ad",0,.35,.19,.33,.09,.26);box("#8ed3c6",.19,.21,.32,.10,.19,.04,.3)}
 if(gear==="pet_wings"){for(let s of [-1,1])ball("#e0eef8",s*.39,.45,-.15,.23,.31,.08,s*(.35+.3*Math.sin(t*4)))}
 if(feed){const bite=Math.max(0,1-(t%3.8)/2.4);if(bite>.02)group(chain(T(0,.53,.60),S(.26*bite,.26*bite,.26*bite)),()=>foodModel(food));for(let i=0;i<3;i++)spark("#f4c378",.42*Math.cos(t*2+i*2),1.18+.12*Math.sin(t*4+i),.2,.065,.065,.06)}
 });
}
function foodModel(id){if(id==="fish_snack"){ball("#78acc7",0,0,0,.39,.20,.10);ball("#6190b1",.40,0,0,.18,.24,.07);ball("#314b6b",-.23,.04,.09,.035,.035,.02)}else if(id==="berry_treat"){for(let i=0;i<4;i++)ball("#b86d9e",(i%2-.5)*.25,(Math.floor(i/2)-.5)*.22,0,.18,.18,.15);ball("#79a481",0,.26,0,.13,.07,.08,.4)}else if(id==="star_fruit"){spark("#edc36b",0,0,0,.48,.50,.6);ball("#92aa6e",0,.43,0,.10,.16,.12,.4)}else{box("#c58d60",0,0,0,.42,.25,.12);for(let s of [-1,1])for(let y of [-.16,.16])ball("#d9a779",s*.40,y,0,.19,.18,.12);for(let x of [-.18,0,.18])ball("#9b6346",x,0,.12,.035,.035,.018)}}
function model(eq,anim="",time=0,active=false){
 parts=[];const ap=eq.appearance||{};skin=SKIN[ap.skin]||SKIN.fair;skinShade=tint(skin,.87);hair=HAIR[ap.hair_color]||HAIR.navy;hairLight=tint(hair,1.17);const height=Math.max(.8,Math.min(1.2,Number(ap.height||100)/100)),width=Math.max(.8,Math.min(1.2,Number(ap.body||100)/100));parent=S(1,height,1);let t=reduced?0:time;let pose=active?Math.min(1,t/.25,Math.max(0,(3.8-t)/.35)):0;let wave=anim==="wave"?pose:0,bow=anim==="bow"?pose*Math.sin(Math.min(t/2.5,1)*Math.PI):0,dance=anim==="dance"?pose:0;
 let jump=(dance*.15+(anim==="jump"?pose*.36:0))*Math.abs(Math.sin(t*5)),sway=dance*.14*Math.sin(t*4)+.025*Math.sin(t*1.5),breath=reduced?0:.012*Math.sin(t*2.1);let turn=anim==="dance"?dance*.20*Math.sin(t*3):0;const outfit=eq.Outfit||ap.basic_outfit||"hoodie",iris=({brown:"#76503b",blue:"#587ba3",green:"#60886b",gray:"#7d8193",violet:"#866baf",amber:"#b88b45"})[ap.eye_color]||"#587ba3";
 group(chain(T(0,jump,0),RZ(sway),RY(turn)),()=>{
 group(S(width,1,width),()=>{for(const s of [-1,1]){let step=dance*.20*Math.sin(t*5+s);group(chain(T(s*.28,.69,0),RZ(step)),()=>{ball("#485b78",0,-.16,0,.245,.43,.24);ball("#e5edf5",0,-.53,.10,.255,.20,.32);ball("#c3d6e8",0,-.65,.12,.26,.075,.32);for(let k=0;k<2;k++)box("#fcfbf7",0,-.47+k*.045,.34,.11,.018,.025)})}
 });
 group(chain(T(0,.95,0),RX(bow*.45),T(0,-.95,0)),()=>{
 group(S(width*(ap.gender==="masculine"?1.07:ap.gender==="feminine"?.94:1),1,width),()=>{
 ball("#485b78",0,.92,0,.48,.26,.33);torso(outfit);let left=-.30+.045*Math.sin(t*1.8)+dance*.75*Math.sin(t*4),right=.30-.045*Math.sin(t*1.8)+wave*1.95+(anim==="cuddle"?pose*.8:0)+dance*.85*Math.sin(t*4+.9);
 arm(-1,outfit,left, -.12-dance*.25, false);
 arm(1,outfit,right,.12+wave*(.55+.38*Math.sin(t*9)),eq.Prop||false);
 });
 group(chain(T(0,breath,0),T(0,1.96,0),RZ(.025+wave*.075*Math.sin(t*3)),S(1.045,1.045,1.045),T(0,-1.96,0)),()=>{
 ball(skin,0,1.96,0,.19,.25,.19);
 ball(skin,0,2.72,.08,ap.face==="oval"?.88:ap.face==="heart"?.97:.95,ap.face==="oval"?.95:.87,.83,0,0,0,.20);
 for(const s of [-1,1]){ball(skin,s*.87,2.65,.035,.17,.23,.14);ball(skinShade,s*.91,2.65,.13,.075,.12,.05)}
 styleHair(ap.hair||"side");
 let blink=!reduced&&Math.abs((t%5.4)-5.14)<.105;let ey=blink?.028:(ap.eye_shape==="almond"?.165:ap.eye_shape==="soft"?.19:ap.gender==="feminine"?.235:ap.gender==="masculine"?.208:.225);
 for(const s of [-1,1]){let x=s*.34;ball("#59444b",x,2.75,.865,.213,ey+.018,.039,s*.035);ball("#fffaf5",x,2.725,.892,.196,ey,.037,s*.035);if(!blink){ball(iris,x,2.72,.924,.149,ey*.84,.025);ball("#263850",x,2.73,.945,.099,ey*.64,.019);ball("#ffffff",x-.044,2.80,.965,.048,.059,.012);ball("#dbe9f4",x+.055,2.66,.962,.021,.026,.009)}ball("#cf8e8b",s*.53,2.43,.760,.123,.049,.020);ball(hair,x,3.045,.82,.15,.025,.025,s*-.08)}
 ball(skin,0,2.52,.90,.064,.046,.038);
 // tiny curved smiling mouth
 for(let i=0;i<9;i++){let x=(i-4)*.022;ball("#9d5b65",x,2.365+.035*(x/.09)**2,.842,.017,.018,.016)}
 headwear(eq.Headwear);facewear(eq.Face);
 });
 });
 });
 parent=I();
 const pets=eq.pets||[],n=pets.length;
 // Shared play cycle: companions approach one another, turn toward each other,
 // hop together, then return to their individual positions.
 const play=n>1?(reduced?0:Math.pow(Math.max(0,Math.sin(t*.48)),4)):0;
 pets.forEach((p,i)=>{
  const lv=Number(p.level||1),side=i%2===0?1:-1,row=Math.floor(i/2),baseX=side*(1.37+row*.89);
  const floating=p.id==="pet_dragon"||p.id==="pet_spirit";
  const pair=Math.floor(i/2)*.72;
  const meetX=side*(.67+pair);const cuddle=anim==="cuddle"?pose:0;
  const x=(baseX*(1-play)+meetX*play)*(1-.25*cuddle);
  const z=.22+row*.48+play*(.87+row*.22)+.12*Math.sin(t*1.5+i);
  const y=(floating?.67+.13*Math.sin(t*2+i):0)+play*.14*Math.abs(Math.sin(t*5));
  const turn=side*-.8*play;
  const feeding=active&&(anim==="feed"&&i===0||anim.startsWith("feed:"+p.id+":"));const food=anim.split(":")[2]||"pet_biscuit";
  group(chain(T(x,y,z),RY(turn),S(.90,.90,.90)),()=>companion(p.id,p.gear,lv,feeding?t:t+i*.45,feeding,food,play));
 });
 if(eq.Effect){for(let i=0;i<8;i++){const a=i*TAU/8+t*.65,y=1.2+.45*Math.sin(a*2+t);const c=eq.Effect==="fireflies"?"#f4d48b":i%2?"#b1c9ed":"#dcb5e4";if(eq.Effect==="fireflies")ball(c,1.28*Math.cos(a),y,1.1*Math.sin(a),.055,.055,.055);else spark(c,1.3*Math.cos(a),y,1.1*Math.sin(a),.085,.085,.08)}}
 return parts
}
function standalone(id,cat){parts=[];parent=I();if(cat==="Pet")companion(id,null,1,0);else if(cat==="Food")foodModel(id);else if(cat==="PetGear")companion("pet_kitten",id,1,0);else if(cat==="Headwear")headwear(id);else if(cat==="Face")facewear(id);else if(cat==="Outfit"){torso(id);arm(-1,id,-.1,0,false);arm(1,id,.1,0,false)}else if(cat==="Prop")prop(id,1,true);else if(cat==="Animation"){if(id==="wave"){ball(skin,0,0,.0,.24,.35,.13);for(let i=0;i<4;i++)ball(skin,-.19+i*.125,.32,.0,.07,.24-(i===3?.05:0),.08);ball(skin,-.27,.04,0,.10,.23,.09,-.5)}else{spark(id==="bow"?"#88b9e2":"#f3c567",0,0,0,.65,.65,.7);spark("#e8d8ae",.66,.48,.04,.17,.17,.2)}}else{ball("#77b2e0",0,0,0,.54,.54,.54,0,0,0,.8);group(RX(.65),()=>ring("#366ea9",0,0,0,.72,.72,.72));spark("#f8d47f",.57,.35,.34,.18,.18,.2)}return parts}
function fitParts(arr,yaw,pitch,aspect){
 let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity;const rot=chain(RX(pitch),RY(yaw));
 for(const o of arr){const m=mul(rot,o.m),rx=Math.abs(m[0])+Math.abs(m[4])+Math.abs(m[8]),ry=Math.abs(m[1])+Math.abs(m[5])+Math.abs(m[9]);x0=Math.min(x0,m[12]-rx);x1=Math.max(x1,m[12]+rx);y0=Math.min(y0,m[13]-ry);y1=Math.max(y1,m[13]+ry)}
 return {center:(y0+y1)/2,extent:Math.max((y1-y0)/2,Math.max(Math.abs(x0),Math.abs(x1))/aspect)*1.16};
}
function draw(canvas,arr,yaw,pitch,center,extent,shadow=false,fit=false){
 let w=canvas.width,h=canvas.height;if(surface.width!==w||surface.height!==h){surface.width=w;surface.height=h}gl.viewport(0,0,w,h);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.useProgram(p);
 const aspect=w/h;
 const fitted=fit?fitParts(arr,yaw,pitch,aspect):null;const view=fitted?chain(S(1/(fitted.extent*aspect),1/fitted.extent,-.09),T(0,-fitted.center,0),RX(pitch),RY(yaw)):chain(S(1/(extent*aspect),1/extent,-.09),RX(pitch),RY(yaw),T(0,-center,0));
 gl.uniformMatrix4fv(loc.uView,false,new Float32Array(view));gl.uniformMatrix4fv(loc.uNormalView,false,new Float32Array(chain(RX(pitch),RY(yaw))));
 for(const o of arr){gl.bindBuffer(gl.ARRAY_BUFFER,o.geo.buf);gl.enableVertexAttribArray(loc.aPos);gl.vertexAttribPointer(loc.aPos,3,gl.FLOAT,false,24,0);gl.enableVertexAttribArray(loc.aNormal);gl.vertexAttribPointer(loc.aNormal,3,gl.FLOAT,false,24,12);gl.uniformMatrix4fv(loc.uModel,false,new Float32Array(o.m));gl.uniform3fv(loc.uInvScale,o.inv);gl.uniform3fv(loc.uColor,o.color);gl.uniform1f(loc.uShine,o.shine);gl.drawArrays(gl.TRIANGLES,0,o.geo.count)}
 const c=canvas.getContext("2d");c.clearRect(0,0,w,h);if(shadow){c.save();c.translate(w/2,h*.935);c.scale(1,.20);let grad=c.createRadialGradient(0,0,0,0,0,w*.25);grad.addColorStop(0,"rgba(36,60,87,.27)");grad.addColorStop(1,"rgba(36,60,87,0)");c.fillStyle=grad;c.fillRect(-w*.25,-w*.25,w*.5,w*.5);c.restore()}c.drawImage(surface,0,0);canvas.dataset.renderState="ready"
}
for(const canvas of document.querySelectorAll(".item-thumb")){
 let id=canvas.dataset.item,cat=canvas.dataset.category;let center=cat==="Headwear"?3.45:cat==="Face"?2.75:cat==="Outfit"?1.34:cat==="Prop"? .14:0;let extent=cat==="Headwear"?1.42:cat==="Face"?.94:cat==="Outfit"?1.10:cat==="Prop"?.80:1.0;
 let saved={};try{saved=JSON.parse(canvas.dataset.saved||document.querySelector("#avatar-stage .chibi-view")?.dataset.equipped||"{}")}catch{}
 if(canvas.dataset.solo!=="1"&&(cat==="Animation"||cat==="Pet"||cat==="PetGear"||cat==="Effect"||cat==="Access"||(cat==="Food"&&saved.pets?.length))){
   const sample={...saved,pets:(saved.pets||[]).map(p=>({...p}))};if(cat==="Pet"&&!sample.pets.some(p=>p.id===id)){sample.pets.push({id,level:1,gear:null})}else if(cat==="PetGear"){if(!sample.pets.length)sample.pets.push({id:"pet_kitten",level:1,gear:null});sample.pets[0].gear=id}if(cat==="Effect")sample.Effect=id;const motion=cat==="Animation"?id:cat==="Food"?"feed:"+sample.pets[0].id+":"+id:"";
   draw(canvas,model(sample,motion,1.0,true),.10,.02,2.1,3.05,true,true);
   if(!reduced&&"IntersectionObserver" in window){let raf=0,last=0,visible=false,start=0;const tick=t=>{if(!visible)return;if(t-last>105){last=t;draw(canvas,model(sample,motion,((t-start)/1000)%3.8,true),cat==="Access"?((t-start)/1000)*.7:.10,.02,2.1,3.05,true)}raf=requestAnimationFrame(tick)};new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;cancelAnimationFrame(raf);if(visible){start=performance.now();raf=requestAnimationFrame(tick)}}).observe(canvas)}
 }else draw(canvas,standalone(id,cat),cat==="Face"?.06:.28,.10,center,extent,false,true)
}
for(const canvas of document.querySelectorAll(".hair-thumb")){let saved={};try{saved=JSON.parse(document.querySelector(".studio-stage .chibi-view")?.dataset.equipped||"{}")}catch{}draw(canvas,model({...saved,appearance:{...saved.appearance,hair:canvas.dataset.hair}}),.16,.04,2.94,1.22,false)}
for(const canvas of document.querySelectorAll(".chibi-view")){
 let initial={};try{initial=JSON.parse(canvas.dataset.equipped||"{}")}catch{}
 let eq={...initial,pets:[...(initial.pets||[])]},selected=new Map(Object.entries(initial).filter(([key])=>key!=="appearance"&&key!=="pets")),yaw=.10,pitch=.055,anim=canvas.dataset.animation||"",start=performance.now(),raf=0,drag=false,lx=0,ly=0,visible=true,showOriginal=false,prev=0;
 const canRotate=canvas.dataset.rotate==="1",preview=canvas.dataset.preview==="1",portrait=canvas.dataset.portrait==="1";
 function render(t=performance.now()){let sec=(t-start)/1000;const current=showOriginal?initial:eq;let motion=showOriginal?(initial.Animation||""):anim;const periodic=!preview&&motion&&!motion.startsWith("feed");let phase=periodic?sec%8:sec;let run=!!motion&&phase<3.8;const h=Number(current.appearance?.height||100)/100;draw(canvas,model(portrait?{...current,pets:[],Effect:null}:current,run?motion:"",run?phase:sec,run),yaw,pitch,(portrait?2.54:2.08)*h,portrait?1.55:3.15,!portrait,!portrait&&!form)}
 function loop(t){if(visible&&t-prev>75){render(t);prev=t}if(visible&&!reduced&&!portrait&&!document.hidden)raf=requestAnimationFrame(loop);else raf=0}
 function update(){cancelAnimationFrame(raf);render();if(!reduced&&visible&&!portrait&&!document.hidden)raf=requestAnimationFrame(loop)}
 if(canRotate){canvas.classList.add("rotatable");canvas.addEventListener("pointerdown",e=>{drag=true;lx=e.clientX;ly=e.clientY;canvas.setPointerCapture(e.pointerId)});canvas.addEventListener("pointermove",e=>{if(!drag)return;yaw+=(e.clientX-lx)*.014;pitch=Math.max(-.32,Math.min(.32,pitch+(e.clientY-ly)*.007));lx=e.clientX;ly=e.clientY;render()});for(const e of ["pointerup","pointercancel"])canvas.addEventListener(e,()=>drag=false);canvas.tabIndex=0;canvas.addEventListener("keydown",e=>{if(["ArrowLeft","ArrowRight"].includes(e.key)){e.preventDefault();yaw+=e.key==="ArrowLeft"?-.25:.25;render()}})}
 const form=document.getElementById("appearance-form");
 if(form){let pending=0;const apply=()=>{const fd=new FormData(form);eq.appearance={gender:fd.get("gender"),skin:fd.get("skin"),hair:fd.get("hair"),hair_color:fd.get("hair_color"),height:Number(fd.get("height")),body:Number(fd.get("body")),eye_color:fd.get("eye_color"),eye_shape:fd.get("eye_shape"),face:fd.get("face"),basic_outfit:fd.get("basic_outfit")};for(const key of ["height","body"])document.getElementById(key+"-value").textContent=eq.appearance[key]+"%";cancelAnimationFrame(pending);pending=requestAnimationFrame(update)};form.addEventListener("input",apply);document.getElementById("appearance-reset")?.addEventListener("click",()=>{form.reset();apply()})}
 if(preview){
 for(const button of document.querySelectorAll(".item-preview"))button.addEventListener("click",()=>{
 const cat=button.dataset.category,id=button.dataset.item;showOriginal=false;const repeat=cat==="Pet"?eq.pets.some(p=>p.id===id):selected.get(cat)===id;start=performance.now();
 if(cat==="Pet"){eq.pets=repeat?eq.pets.filter(p=>p.id!==id):[...eq.pets,(initial.pets||[]).find(p=>p.id===id)||{id,level:1,gear:null}];anim=""}
 else if(cat==="PetGear"){if(repeat)selected.delete(cat);else selected.set(cat,id);eq.pets=eq.pets.map((p,i)=>i===0?{...p,gear:repeat?null:id}:p)}
 else if(repeat){selected.delete(cat);if(cat==="Animation"){anim="";delete eq.Animation}else if(cat==="Food")anim="";else if(cat!=="Access")delete eq[cat]}
 else {selected.set(cat,id);if(cat==="Animation"){anim=id;eq.Animation=id}else if(cat==="Food"){anim=eq.pets.length?"feed:"+eq.pets[0].id+":"+id:""}else if(cat!=="Access"){eq[cat]=id;anim=""}else{anim="";yaw+=.6}}
 for(const b of document.querySelectorAll(".item-preview")){const active=b.dataset.category==="Pet"?eq.pets.some(p=>p.id===b.dataset.item):selected.get(b.dataset.category)===b.dataset.item;b.setAttribute("aria-pressed",String(active));b.closest(".shop-item")?.classList.toggle("is-selected",active)}
 const title=document.getElementById("preview-label");if(title)title.textContent=repeat?"Removed from preview":"Trying on · "+button.dataset.name;
 const action=document.getElementById("shop-action"),item=button.closest(".shop-item");
 if(action&&item){const form=item.querySelector(".item-action-form"),submit=form?.querySelector("button");action.onclick=null;action.disabled=true;
 if(submit&&item.dataset.owned==="1"&&cat==="PetGear"){action.disabled=false;action.textContent="Manage pet gear";action.onclick=()=>form.requestSubmit(submit)}
 else if(submit&&item.dataset.owned==="1"){const before=cat==="Pet"?(initial.pets||[]).some(p=>p.id===id):initial[cat]===id;const after=cat==="Pet"?eq.pets.some(p=>p.id===id):eq[cat]===id;const remove=before&&!after;const equip=after&&!before; if(remove||equip){submit.value=remove?"remove":"equip";action.disabled=false;action.textContent=remove?"Remove from outfit":"Equip item";action.onclick=()=>form.requestSubmit(submit)}else action.textContent="No change to save"}
 else if(submit&&!repeat){action.disabled=submit.disabled;action.textContent=submit.disabled?"Not enough XP":"Buy · "+item.dataset.price+" XP";action.onclick=()=>form.requestSubmit(submit)}
 else action.textContent=repeat?"Select an item":"Pass active"}

 const compare=document.getElementById("compare-avatar");if(compare)compare.textContent="Compare";update()
 });
 document.getElementById("reset-avatar")?.addEventListener("click",()=>{eq={...initial,pets:[...(initial.pets||[])]};selected=new Map(Object.entries(initial).filter(([key])=>key!=="appearance"&&key!=="pets"));document.querySelectorAll(".item-preview").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.category==="Pet"?eq.pets.some(p=>p.id===b.dataset.item):selected.get(b.dataset.category)===b.dataset.item)));const action=document.getElementById("shop-action");if(action){action.disabled=true;action.textContent="Select an item";action.onclick=null}showOriginal=false;anim="";yaw=.10;pitch=.055;document.querySelectorAll(".shop-item").forEach(e=>e.classList.remove("is-selected"));document.getElementById("preview-label").textContent="Your current look";document.getElementById("compare-avatar").textContent="Compare";update()});
 document.getElementById("compare-avatar")?.addEventListener("click",e=>{showOriginal=!showOriginal;e.currentTarget.textContent=showOriginal?"Show try-on":"Compare";update()});
 }
 canvas.closest(".avatar-panel")?.querySelector("[data-replay]")?.addEventListener("click",()=>{anim=canvas.dataset.animation||eq.Animation||"wave";start=performance.now();update()});
 if("IntersectionObserver" in window)new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;if(visible)update();else{cancelAnimationFrame(raf);raf=0}}).observe(canvas);
 document.addEventListener("visibilitychange",()=>{if(!document.hidden&&visible)update();else cancelAnimationFrame(raf)});
 update();
}
})();
