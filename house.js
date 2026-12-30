// A photo of a real house (see make_house.py) in a moving storm. The graphics chip (WebGL) adds clouds, wind, rain, water, lights and smoke.
// It follows scene({...}) from storm.js. If the computer cannot draw it, the photo stays still.
(()=>{
const hero=document.querySelector('.hero'),root=document.documentElement;if(!hero)return;
const VERT='attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';
const FRAG=`precision highp float;
// p is a place on the photo: x 0..2400, y 0..1708 (y grows down). The house stands on y=1385.
uniform sampler2D A,B,C,D,E;uniform vec2 R,M;uniform vec3 V;uniform float T,water,power,tree,hole,gone,fire,danger,wild,flash,bolt;
float h1(float n){return fract(sin(n*127.1)*43758.5453);}
float h2(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float n2(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+1.),f.x),f.y);}
float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<5;i++){s+=a*n2(p);p=mat2(1.6,1.2,-1.2,1.6)*p;a*=.5;}return s;}
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
float rain(vec2 q){float s=0.;for(int i=0;i<4;i++){float k=float(i),z=9.+k*8.;vec2 a=q*rot(-.20-.10*wild)*vec2(z*1.7,z*.115);a.y+=T*(2.6+.35*k);a.x+=k*3.7;float c=floor(a.x),o=h1(c+k*31.);a.y+=o*9.;float f=h2(vec2(c,floor(a.y))),v=fract(a.y);
  s+=step(1.-(.10+.42*wild),f)*smoothstep(.11,.0,abs(fract(a.x)-.5))*smoothstep(0.,.25,v)*smoothstep(.62,.25,v)*(.42-.075*k);}return s;}

const vec3 G=vec3(.2126,.7152,.0722);
vec2 at(vec2 p){float x=p.x<-1600.?-3200.-p.x:p.x>2800.?5600.-p.x:p.x,y=p.y>1700.?3400.-p.y:p.y;return vec2((x+1600.)/4400.,clamp(y/1708.,.002,.998));}
vec3 sky(vec2 p){
 float y=max((1290.-p.y)/1290.,0.);vec2 q=vec2((p.x-700.)/1500.+M.x*.03,.55)/(y*.8+.16);
 float a=fbm(q*.62+vec2(T*.030,T*.010)),c=fbm(q*1.25+a*2.3+vec2(T*.052,0.)),e=fbm(q*3.1+c*1.6+vec2(T*.07,3.));
 vec3 low=mix(vec3(.60,.40,.30),vec3(.27,.33,.36),wild),top=mix(vec3(.10,.15,.21),vec3(.055,.080,.10),wild);
 vec3 s=mix(low,top,smoothstep(0.,.62,y));
 vec3 lit=mix(vec3(.62,.44,.38),vec3(.34,.40,.43),wild),dk=mix(vec3(.07,.09,.12),vec3(.028,.040,.052),wild);
 s=mix(s,mix(dk,lit,smoothstep(.30,.92,c*.72+e*.34)*(1.-.55*y)),smoothstep(.30,.60,a+.28*c)*(.62+.38*smoothstep(0.,.3,y)));
 float bx=bolt*1500.+900.;s+=vec3(.55,.65,.85)*flash*(.22+smoothstep(.35,.8,c))*(.35+.8*exp(-abs(p.x-bx)/420.));
 if(flash>.02){float X=bx+170.*(n2(vec2(p.y*.006,bolt*50.))-.5)+52.*(n2(vec2(p.y*.028,bolt*90.))-.5)+16.*(n2(vec2(p.y*.11,bolt*30.))-.5);s+=vec3(.85,.92,1.)*flash*(3.2/(abs(p.x-X)+1.8)+26./(abs(p.x-X)+60.)*.35);}
 return s;}
vec4 layer(sampler2D t,vec2 u){return any(lessThan(u,vec2(0.)))||any(greaterThan(u,vec2(1.)))?vec4(0.):texture2D(t,u);}
vec4 fallen(vec2 p){vec2 d=p-vec2(-250.,1410.);float a=(1.-tree)*(1.-tree)*1.0,c=cos(a),s=sin(a);d=mat2(c,-s,s,c)*d;return layer(D,(d+vec2(250.,1110.))/vec2(1700.,1300.));}
vec3 light(vec3 c){float l=dot(c,G);c=mix(vec3(l),c,mix(.72,.50,wild))*pow(l+.03,-.26);return c;}
// The photo in the light of the storm.
vec3 view(vec2 p){
 vec3 L=texture2D(C,at(p)).rgb;
 vec2 g=vec2(T*.9,T*.6);float gust=.45+.55*n2(vec2(T*.35-p.x*.0009,3.));
 vec2 o=vec2(n2(p*.011-g*vec2(1.6,.4))-.35+.45*(n2(p*.045-g*4.)-.5),.5*(n2(p*.013+g+9.)-.5))*L.g*(5.+30.*wild)*gust*smoothstep(1250.,350.,p.y);
 if(p.x>2095.&&p.x<2240.&&p.y>670.&&p.y<900.){float k=smoothstep(2236.,2110.,p.x)*smoothstep(670.,700.,p.y)*smoothstep(900.,865.,p.y);o.y+=k*(5.+11.*wild)*sin(p.x*.055+T*(5.+5.*wild));}
 vec2 u=at(p+o);vec3 a=texture2D(A,u).rgb,m=texture2D(B,u).rgb;a*=a;m.g=pow(m.g,1.7);vec3 al=light(a);
 if(p.y>1392.){float w=n2(vec2(p.x*.004-T*.8,p.y*.02));al*=.82+.36*w*(.4+.6*wild);}
 float on=1.-gone;
 if(hole>.01){vec4 h=layer(E,(p-vec2(1368.,712.))/vec2(187.,202.));h.rgb*=h.rgb;al=mix(al*(1.-.0),h.rgb/max(h.a,.01),h.a*hole*on);}
 if(tree>.01&&gone<.5){float sh=fallen(p-vec2(26.,34.)).a*.5+fallen(p-vec2(60.,70.)).a*.25;al*=1.-sh*smoothstep(.5,1.,tree)*L.b;m.g*=1.-sh;}
 float W=power*(.94+.06*n2(vec2(T*7.,3.)))*on*(1.-fire*.5),fl=fire*on*(.65+.5*n2(vec2(T*8.,1.))),l=dot(a,G);
 vec3 amb=mix(vec3(.33,.31,.32),vec3(.112,.146,.170),wild)+vec3(.55,.66,.85)*flash;
 // grey sky light from above, darker near the ground
 vec3 c=al*amb*(1.08-.30*smoothstep(600.,1500.,p.y));
 vec3 warm=vec3(1.,.54,.21);c+=al*L.r*(W*warm*.62+fl*vec3(1.35,.42,.08)*1.25);
 vec3 room=warm*(.62+.65*n2(p*vec2(.022,.013)+4.))*(.75+1.3*min(l,.5));float f=n2(vec2(p.x*.030,p.y*.024+T*3.4))*.7+.5*n2(vec2(p.x*.085,p.y*.06+T*6.5));
 vec3 burn=mix(vec3(.50,.06,.01),vec3(2.4,1.0,.22),smoothstep(.35,.95,f+.12));
 c=mix(c,room*W+al*amb*.15,m.g*W*.95);c=mix(c,burn,m.g*fire*on);
 if(danger>.01){float b=pow(.5+.5*sin(T*3.1),3.);c+=al*danger*b*vec3(.75,.045,.03)*smoothstep(1500.,-100.,p.x)*smoothstep(500.,1300.,p.y);}
 float air=(1.-smoothstep(0.,1.,L.b))*smoothstep(500.,1200.,p.y)*step(p.y,1400.);c=mix(c,mix(vec3(.20,.17,.15),vec3(.085,.108,.120),wild)*(1.+flash),.38*air*(.5+.5*wild));
 c=mix(c,sky(p),m.r);
 if(tree>.01&&gone<.5){vec4 t=fallen(p);t.a*=smoothstep(.02,.12,tree);vec3 q=t.rgb/max(t.a,.01);q*=q;c=mix(c,light(q)*(amb*.95+L.r*W*warm*.4),clamp(t.a,0.,1.));}
 return c;}
void main(){
 vec2 f=vec2(gl_FragCoord.x,R.y-gl_FragCoord.y),p=V.xy+f*V.z+M*vec2(14.,6.);vec2 q=(gl_FragCoord.xy-.5*R)/R.y;
 float ft=min(water/.3048,6.6),yw=1387.-28.6*ft,wet=step(.02,water);
 vec3 c;
 if(p.y<yw-6.){c=view(p);}
 else{
  // flat water or wet grass: far water is close to yw, near water is lower on the picture
  float eye=max(26.,150.-28.6*ft),z=eye/(p.y-yw+eye),far=1.-z;vec2 g=vec2((p.x-1100.)*z,900.*z)*.012;
  if(wet>.5){
   vec2 s=vec2(T*.55,T*.30);float e=.05;
   #define WV(a) (n2((a)*vec2(1.,2.2)+s)+.55*n2((a)*vec2(2.3,4.8)-s*1.7)+.26*n2((a)*vec2(6.5,12.)+s*3.1))
   vec2 G2=vec2((p.x-1100.)*z*.020,46.*z);float a=WV(G2),dx=(a-WV(G2+vec2(e,0.)))/e,dy=(a-WV(G2+vec2(0.,e)))/e;
   float am=.35+.65*wild,near=smoothstep(1.,.25,z);
   vec2 r=vec2(p.x+dx*am*(1.+17.*near),2.*yw-p.y+dy*am*(1.+15.*near));r.y=min(r.y,yw-1.-abs(dy)*2.);r.y=yw-(yw-r.y)*(1.+.7*near);
   vec3 rf=view(r)*.92;float fr=clamp(.97-.40*near+.20*(dy+dx)*am,.10,.96);
   vec3 mud=mix(vec3(.030,.033,.029),vec3(.058,.056,.042),n2(G2*.4+T*.1))*(1.+flash*4.);
   c=mix(mud,rf,fr);c+=vec3(.05,.06,.065)*smoothstep(1.35,1.62,a)*am*(1.+3.*flash);
   // rings of the rain
   vec2 rp=vec2((p.x-1100.)*z*.055,120.*z);vec2 id=floor(rp);float ph=fract(T*1.5+h2(id)),ds=length(fract(rp)-.5);c+=vec3(.085,.10,.11)*smoothstep(.05,0.,abs(ds-ph*.45))*(1.-ph)*am*near;
   float hs=texture2D(C,at(vec2(p.x,yw-30.))).b;vec3 over=view(p);float edge=yw+(n2(vec2(p.x*.03,T*.8))-.5)*5.+2.*sin(p.x*.02+T);
   c+=vec3(.13,.145,.15)*hs*smoothstep(9.,0.,abs(p.y-edge-3.))*(.3+.7*n2(vec2(p.x*.05+T*.6,T*.5)));
   c=mix(over,c,smoothstep(edge-1.5,edge+1.5,p.y));c=mix(c,over*.6,.32*exp(-(p.y-yw)*.05)*(1.-wild*.4));
  }else{
   c=view(p);float pud=smoothstep(.50,.66,fbm(vec2(p.x*.0035/(.4+far),far*7.)+4.))*smoothstep(1400.,1440.,p.y)*(.15+.85*wild);
   if(pud>.02){vec2 r=vec2(p.x+(n2(vec2(p.x*.05,p.y*.2+T*3.))-.5)*14.,2770.-p.y-(p.y-1387.)*.8);c=mix(c,view(r)*.9+.006,pud*.62);}
  }
 }
 if(fire>.01&&gone<.5){for(int i=0;i<3;i++){vec2 o=i==0?vec2(1195.,1130.):i==1?vec2(1466.,1140.):vec2(1178.,905.);vec2 z=vec2(p.x-o.x,o.y-p.y)/1000.;float y=max(z.y,0.),s=i==2?.7:1.;z.x-=y*.30+y*y*.55;
  float wd=(.045+y*.30)*s,d=fbm(z*vec2(9.,6.5)+vec2(-T*.22+float(i)*7.,-T*.85)),e=fbm(z*vec2(22.,16.)+vec2(0.,-T*1.6)+d*2.4);
  float m=smoothstep(wd,wd*.10,abs(z.x+.06*(d-.5)))*smoothstep(-.01,.04,z.y)*smoothstep(.22,.52,d*.6+e*.5)*fire*smoothstep(1.15,.25,y);
  vec3 sm=mix(vec3(.010,.010,.011),vec3(.085,.085,.088),smoothstep(.3,.8,e))*(1.+flash*3.)+vec3(.55,.15,.02)*smoothstep(.10,.0,y)*e*e;c=mix(c,sm,clamp(m,0.,1.)*.95);}}
 float mist=fbm(vec2(p.x*.0014-T*.16,p.y*.0042+T*.02));c+=vec3(.036,.046,.052)*wild*smoothstep(.35,.85,mist)*smoothstep(500.,1300.,p.y)*(1.+2.*flash);
 c+=rain(q+M*.02)*mix(vec3(.10,.095,.09),vec3(.125,.150,.165),wild)*(.55+flash*1.6);
 c*=1.45;c=c*(2.51*c+.03)/(c*(2.43*c+.59)+.14);c=pow(clamp(c,0.,1.),vec3(.4545));c*=1.-.30*dot(q*vec2(.45,1.),q*vec2(.45,1.));c+=(h2(gl_FragCoord.xy+fract(T)*61.)-.5)*.026;
 gl_FragColor=vec4(c,1.);}`;
const cv=document.createElement('canvas');cv.id='real';cv.setAttribute('aria-hidden','true');
const gl=cv.getContext('webgl',{antialias:false,alpha:false,powerPreference:'high-performance'});root.classList.add('real');if(!gl||gl.getShaderPrecisionFormat(gl.FRAGMENT_SHADER,gl.HIGH_FLOAT).precision<23){hero.classList.add('photo');return}
const old=document.getElementById('scene');
// The last picture of the page before is shown until the new one is ready, so changing pages does not blink.
try{const p=sessionStorage.getItem('storm-picture');if(p)hero.style.backgroundImage=`url(${p})`}catch{}
old.after(cv);
const giveUp=why=>{console.warn('The moving storm is off:',why);cv.remove();hero.style.backgroundImage='';hero.classList.add('photo')};
const par=gl.getExtension('KHR_parallel_shader_compile'),pr=gl.createProgram();
for(const[k,s]of[[gl.VERTEX_SHADER,VERT],[gl.FRAGMENT_SHADER,FRAG]]){const x=gl.createShader(k);gl.shaderSource(x,s);gl.compileShader(x);gl.attachShader(pr,x)}
gl.bindAttribLocation(pr,0,'a');gl.linkProgram(pr);
const tex={},want={};
const load=(name,file)=>want[name]||=new Promise((ok,no)=>{const i=new Image();i.onload=()=>{const t=gl.createTexture();gl.activeTexture(gl.TEXTURE7);gl.bindTexture(gl.TEXTURE_2D,t);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,i);
 for(const[k,v]of[[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]])gl.texParameteri(gl.TEXTURE_2D,k,v);tex[name]=t;ok();draw()};i.onerror=()=>no(file);i.src='/photo/'+file});
const now={water:0,power:1,tree:0,hole:0,gone:0,fire:0,danger:0,wild:.35},to={...now},U={};let ready=false,seen=true,scale=1,top=Math.min(2,Math.max(1,devicePixelRatio||1)),good=0,last=0,clock=20+Math.random()*60,slow=0,n=0,asked=0,flash=0,next=5,bolt=.2,first=true;
const none=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,none);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(4));
const simple=window.scene;
window.scene=f=>{simple(f);const feet=Math.max(0,+f.water||0),bad=feet>=1||f.tree||f.power||f.gone||f.leak||f.fire||f.danger;
 Object.assign(to,{water:feet?Math.min(3.1,.12+feet*.3048):0,power:f.power||f.gone?0:1,tree:f.tree?1:0,hole:f.leak?1:0,gone:f.gone?1:0,fire:f.fire?1:0,danger:f.danger?1:0,wild:bad?1:f.wet?.75:.35});if(f.tree&&now.tree<.1||f.gone&&now.gone<.1)next=0;draw()};
const quiet=()=>root.classList.contains('still')||matchMedia('(prefers-reduced-motion:reduce)').matches;
const size=()=>{const w=Math.max(2,Math.round(hero.clientWidth*scale)),h=Math.max(2,Math.round(hero.clientHeight*scale));if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h}};
// Where the photo sits: beside the words on a wide screen, under them on a phone.
const place=()=>{const w=hero.clientWidth,h=hero.clientHeight;if(w<=820){const k=Math.max(.17,w/2300);return[1130-w/2/k,1385-(h-96)/k,1/k]}
 const k=h/1690,x=Math.max(w*.5,w-2790*k);return[-x/k,1385-h*.655/k,1/k]};
function paint(dt){
 for(const k in now){const s={water:.9,tree:2.6,wild:1.4,power:7,gone:99}[k]||2.2;now[k]+=(to[k]-now[k])*(dt?1-Math.exp(-dt*s):1);if(Math.abs(to[k]-now[k])<.03)now[k]+=Math.sign(to[k]-now[k])*Math.min(Math.abs(to[k]-now[k]),dt*.05)}
 if(dt){clock+=dt;next-=dt;if(next<0&&now.wild>.6){flash=1;bolt=-.9+Math.random()*1.1;next=8+Math.random()*9}flash*=Math.exp(-dt*3.4);if(flash<.01)flash=0}
 const[x,y,z]=place(),css=getComputedStyle(hero),broken=now.gone>.5&&tex.ruin&&tex.ruinMask;size();gl.viewport(0,0,cv.width,cv.height);
 [broken?tex.ruin:tex.house,broken?tex.ruinMask:tex.mask,tex.light,tex.tree||none,tex.hole||none].forEach((t,i)=>{gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,t)});
 gl.uniform2f(U.R,cv.width,cv.height);gl.uniform2f(U.M,+css.getPropertyValue('--mx')||0,+css.getPropertyValue('--my')||0);gl.uniform3f(U.V,x,y,z*hero.clientWidth/cv.width);gl.uniform1f(U.T,clock);gl.uniform1f(U.flash,flash);gl.uniform1f(U.bolt,bolt);
 for(const k in now)gl.uniform1f(U[k],now[k]);gl.drawArrays(gl.TRIANGLES,0,3);if(first){first=false;cv.classList.add('on')}}
function draw(){if(!asked&&ready)asked=requestAnimationFrame(tick)}
function tick(t){asked=0;if(!seen||document.hidden){last=0;return}
 if(quiet()){paint(0);last=0;return}
 const dt=last?Math.min(.1,(t-last)/1000):.016;last=t;paint(dt);
 // Too slow on this computer? Draw fewer points.
 slow+=dt;if(++n===24){const ms=slow/24*1000;if(ms>21&&scale>.4){top=scale*.95;scale=Math.max(.4,scale*(ms>34?.72:.87));good=0}else if(ms<17.6&&++good>3&&scale*1.15<=top){scale*=1.15;good=0}slow=n=0}
 asked=requestAnimationFrame(tick)}
const start=()=>{if(!gl.getProgramParameter(pr,gl.LINK_STATUS))return giveUp(gl.getProgramInfoLog(pr)||gl.getAttachedShaders(pr).map(s=>gl.getShaderInfoLog(s)).join(' '));
 gl.useProgram(pr);gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);const a=0;gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);
 for(const k of ['R','M','V','T','flash','bolt',...Object.keys(now)])U[k]=gl.getUniformLocation(pr,k);['A','B','C','D','E'].forEach((k,i)=>gl.uniform1i(gl.getUniformLocation(pr,k),i));
 Object.assign(now,to);Promise.all([load('house','house.jpg'),load('mask','house_mask.webp'),load('light','light.webp')]).then(()=>{ready=true;draw();load('tree','tree.webp');load('hole','hole.webp');load('ruin','ruin.jpg');load('ruinMask','ruin_mask.webp')}).catch(giveUp)};
const wait=()=>par&&!gl.getProgramParameter(pr,par.COMPLETION_STATUS_KHR)?setTimeout(wait,30):start();wait();
cv.addEventListener('webglcontextlost',e=>{e.preventDefault();ready=false;giveUp('the graphics chip stopped')});
new IntersectionObserver(e=>{seen=e[0].isIntersecting;draw()}).observe(hero);document.addEventListener('visibilitychange',draw);addEventListener('resize',draw);
new MutationObserver(draw).observe(root,{attributes:true,attributeFilter:['class']});
addEventListener('pagehide',()=>{if(!ready)return;try{paint(0.001);const s=document.createElement('canvas');s.width=640;s.height=Math.round(640*cv.height/cv.width);s.getContext('2d').drawImage(cv,0,0,s.width,s.height);sessionStorage.setItem('storm-picture',s.toDataURL('image/jpeg',.7))}catch{}});
window.house={now,to,info:()=>({scale,w:cv.width,h:cv.height,ready})};
})();
