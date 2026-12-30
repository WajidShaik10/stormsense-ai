// The storm picture on every page. It shows what the customer told us: scene({water:3, power:true, tree:true, ...})
{
const S=(n,a='',k='')=>`<${n} ${a}>${k}</${n}>`,many=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join('');
const wave=(y,h)=>`M0 ${y}`+many(16,i=>`q50 ${i%2?h:-h} 100 0`)+'V500H0Z';
const cloud=(x,y,s,c)=>S('g',`transform="translate(${x} ${y}) scale(${s})"`,S('path',`class="${c}" d="M20 62a30 30 0 0 1 4-59 44 44 0 0 1 80-8 34 34 0 0 1 52 22 24 24 0 0 1 2 45z"`));
const sky=(id,a,b,c)=>`<linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${a}"/><stop offset=".55" stop-color="${b}"/><stop offset="1" stop-color="${c}"/></linearGradient>`;
const arm='M0 -14C34 -44 78 -34 92 4C70 -16 40 -14 22 6Z';
const leaf=r=>`<path transform="rotate(${r})" d="M0 0C22 -22 56 -20 74 6C50 -4 26 0 0 0Z"/>`;
const hero=document.querySelector('.hero');
hero.insertAdjacentHTML('afterbegin',`<svg id="scene" viewBox="0 0 1440 320" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
<defs>${sky('calm','#0d5c75','#2f94a3','#ffc79a')}${sky('wild','#0b2433','#1f4a5c','#6d8f96')}${sky('alarm','#2a0f1c','#7a2430','#f08a5d')}</defs>
<rect width="1440" height="320" fill="url(#calm)"/><rect class="sky wild" width="1440" height="320" fill="url(#wild)"/><rect class="sky alarm" width="1440" height="320" fill="url(#alarm)"/>
<circle class="sun" cx="860" cy="196" r="44" fill="#ffe3b8"/>
<g transform="translate(872 92) scale(.84 .7)"><g class="spin" fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round"><path d="M17 0 L18 2 L18 5 L18 8 L18 11 L17 14 L15 17 L14 20 L11 23 L8 25 L5 28 L1 30 L-3 31 L-8 32 L-13 32 L-18 31 L-23 30 L-29 28 L-34 25 L-39 21 L-44 16 L-48 10 L-51 4 L-54 -3 L-56 -11 L-56 -20 L-56 -29 L-54 -38 L-50 -48 L-45 -57 L-39 -66 L-31 -74 L-21 -82 L-10 -88" stroke-width="13" stroke-opacity="0.95"/><path d="M0 17 L-2 18 L-5 18 L-8 18 L-11 18 L-14 17 L-17 15 L-20 14 L-23 11 L-25 8 L-28 5 L-30 1 L-31 -3 L-32 -8 L-32 -13 L-31 -18 L-30 -23 L-28 -29 L-25 -34 L-21 -39 L-16 -44 L-10 -48 L-4 -51 L3 -54 L11 -56 L20 -56 L29 -56 L38 -54 L48 -50 L57 -45 L66 -39 L74 -31 L82 -21 L88 -10" stroke-width="7" stroke-opacity="0.5"/><path d="M-17 0 L-18 -2 L-18 -5 L-18 -8 L-18 -11 L-17 -14 L-15 -17 L-14 -20 L-11 -23 L-8 -25 L-5 -28 L-1 -30 L3 -31 L8 -32 L13 -32 L18 -31 L23 -30 L29 -28 L34 -25 L39 -21 L44 -16 L48 -10 L51 -4 L54 3 L56 11 L56 20 L56 29 L54 38 L50 48 L45 57 L39 66 L31 74 L21 82 L10 88" stroke-width="13" stroke-opacity="0.95"/><path d="M-0 -17 L2 -18 L5 -18 L8 -18 L11 -18 L14 -17 L17 -15 L20 -14 L23 -11 L25 -8 L28 -5 L30 -1 L31 3 L32 8 L32 13 L31 18 L30 23 L28 29 L25 34 L21 39 L16 44 L10 48 L4 51 L-3 54 L-11 56 L-20 56 L-29 56 L-38 54 L-48 50 L-57 45 L-66 39 L-74 31 L-82 21 L-88 10" stroke-width="7" stroke-opacity="0.5"/></g></g>
<g class="drift a">${cloud(120,70,1,'c1')}${cloud(620,40,.8,'c1')}${cloud(1180,56,1.1,'c1')}</g><g class="drift b">${cloud(380,110,.9,'c2')}${cloud(980,24,1.3,'c2')}</g>
<path class="bolt" d="M1000 40l-34 74h26l-20 62 62-86h-28l22-50z" fill="#ffe9a8"/>
<g class="sea far"><path d="${wave(206,9)}" fill="#1c7485"/></g><g class="sea near"><path d="${wave(226,11)}" fill="#0f5a6d"/></g>
<path d="M760 320C800 250 880 238 980 238H1440V320Z" fill="#3e6b4f"/><path d="M760 320C820 268 900 256 1010 256H1440V320Z" fill="#335a43"/>
<g transform="translate(980 240)"><path d="M-6 0C2 -50 -4 -90 12 -132l9 2C8 -88 12 -46 8 0Z" fill="#6b4a35"/><g transform="translate(16 -132)"><g class="palm" fill="#1f6b4d">${[-168,-125,-60,-14,24].map(leaf).join('')}${[195,150].map(leaf).join('')}</g></g></g>
<g transform="translate(1100 240)">
 <path d="M0 0V-86H190V0Z" fill="#fff4e4"/><path d="M130 0V-86H190V0Z" fill="#e4d3c0"/>
 <g class="roof"><path d="M-18 -82L46 -140H150L208 -82Z" fill="#d9573f"/><path d="M130 -82L150 -140L208 -82Z" fill="#a93d2d"/><path d="M52 -128v-26h20v26z" fill="#8c3a2c"/></g>
 <path class="hole" d="M0 -84l22 -16 20 18 26 -28 24 24 30 -20 26 22 20 -14 22 14v14H0Z" fill="#8a6a55"/>
 <path d="M76 0V-52H106V0Z" fill="#0c6a85"/><circle cx="100" cy="-24" r="2.5" fill="#ffd9a0"/>
 <g class="lamp"><path d="M18 -62h40v30h-40z"/><path d="M142 -62h34v30h-34z"/></g><path d="M38 -62v30M18 -47h40M159 -62v30M142 -47h34" stroke="#fff" stroke-width="3"/>
 <g class="tree"><path d="M-70 4L120 -118l8 10L-56 6Z" fill="#6b4a35"/><g fill="#2c7a50"><circle cx="112" cy="-126" r="24"/><circle cx="140" cy="-112" r="26"/><circle cx="128" cy="-142" r="22"/></g></g>
 <g class="smoke" fill="#f0c27a">${many(3,i=>`<circle cx="${84+i*26}" cy="-120" r="${11+i*2}" style="animation-delay:${-i*.9}s"/>`)}</g>
</g>
<g class="flood"><g class="sea near"><path d="${wave(0,5)}" fill="#1a7f95" fill-opacity=".88"/></g></g>
<g class="rain" stroke="#dff1f5" stroke-width="2" stroke-linecap="round">${many(54,i=>`<path d="M${(i*197)%1500} -30l-7 26" style="animation-delay:${-((i*37)%90)/100}s"/>`)}</g></svg>`);
const pic=document.getElementById('scene'),tags=document.getElementById('tags');
let before='';
window.scene=f=>{const feet=Math.max(0,+f.water||0),wild=feet>=1||f.tree||f.power||f.gone||f.leak;
 pic.style.setProperty('--rise',(feet?240-Math.min(9,Math.max(.6,feet))*10:330)+'px');
 pic.setAttribute('class',Object.entries({danger:f.danger||f.fire,wild,dark:f.power,tree:f.tree,gone:f.gone,fire:f.fire,rainy:wild||f.wet}).filter(x=>x[1]).map(x=>'is-'+x[0]).join(' '));
 if(!tags)return;const t=[f.danger&&'Someone may be in danger',f.fire&&'Fire, smoke or gas',feet&&`Water: ${feet} ft`,f.power&&'Power is out',f.gone&&'House destroyed',f.tree&&'Tree on the house',f.leak&&'Roof damaged'].filter(Boolean);
 if(t.join()===before)return;before=t.join();tags.replaceChildren(...t.map((x,i)=>{const s=document.createElement('span');s.textContent=x;s.style.animationDelay=i*.09+'s';return s}))};
// From the chat form and the claim: lists of {question, answer} and {problem}.
window.sceneOf=(form,also)=>{const a=w=>form.find(f=>f.question.includes(w))?.answer,has=w=>also.some(f=>f.problem.includes(w));
 scene({water:a('How deep'),power:a('power out')==='yes',gone:a('destroyed')==='yes',danger:a('in danger')==='yes',fire:a('smell of gas')==='yes',tree:has('tree fell'),leak:has('roof'),wet:also.length>0})};
// The damage meter: a house that fills up. was = the last number shown, so it moves from there.
const HOUSE='M4 46L50 8L96 46H86V94H14V46Z';let shape=0;
window.meter=(d,was=0)=>{const box=document.createElement('div'),p=d.percent,k='house'+shape++,mk=(t,x,c)=>{const e=document.createElement(t);e.textContent=x;if(c)e.className=c;return e};
 box.className='meter';box.dataset.heat=p>=70?'high':p>=30?'mid':'low';
 box.innerHTML=`<svg viewBox="0 0 100 100" aria-hidden="true"><clipPath id="${k}"><path d="${HOUSE}"/></clipPath><path d="${HOUSE}" class="empty"/><g clip-path="url(#${k})"><g class="fill"><path d="M-60 6q15 -9 30 0t30 0 30 0 30 0 30 0 30 0 30 0V130H-60z"/></g></g><path d="${HOUSE}" class="edge"/></svg>`;
 const right=mk('div','','read'),num=mk('strong',was+'%'),track=mk('div','','track'),bar=mk('i',''),list=mk('ul','');right.append(num,mk('span','Damage score','name'),track,list);track.append(bar);box.append(right);
 num.setAttribute('aria-label',p+' percent damage');
 list.append(...(d.parts.length?d.parts.map(x=>{const li=mk('li',x.words);li.append(mk('b','+'+x.points));return li}):[mk('li','No house damage found yet')]));
 const put=v=>{num.textContent=Math.round(v)+'%';bar.style.transform=`scaleX(${v/100})`;box.style.setProperty('--fill',(88-v*.92)+'px')};put(was);
 const calm=document.documentElement.classList.contains('still')||matchMedia('(prefers-reduced-motion:reduce)').matches;
 if(calm||p===was)put(p);else{box.classList.add('moving');let t0;const step=t=>{t0??=t;const x=Math.min(1,(t-t0)/1300),e=1-(1-x)**3;put(was+(p-was)*e);if(x<1)requestAnimationFrame(step);else box.classList.remove('moving')};requestAnimationFrame(step);setTimeout(()=>{put(p);box.classList.remove('moving')},1600)}
 return box};
// One agent message, drawn as short text and cards. Every word is set as text, never as code.
const SVG={ok:'<path d="M5 12.500l4.500 4.500L19 7.500"/>',ask:'<path d="M9 9a3 3 0 1 1 4.500 2.600c-1 .6-1.500 1.200-1.500 2.400M12 17.500v.1"/>',shield:'<path d="M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6z"/>',alert:'<path d="M12 4l9 16H3zM12 10v4M12 17v.1"/>'};
const icon=n=>{const i=document.createElement('i');i.className='ic '+n;i.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true">${SVG[n]}</svg>`;return i};
window.bubble=text=>{const mk=(t,x,c)=>{const e=document.createElement(t);if(x!=null)e.textContent=x;if(c)e.className=c;return e},out=mk('div',null,'blocks');let card=null;
 for(const raw of text.split('\n')){const line=raw.trim();if(!line){card=null;continue}
  const claim=line.match(/^Your claim number is (\d+)\.$/),head={'This is what I understood:':['ok','What I understood'],'About your policy:':['shield','Your policy'],'Please do this now:':['alert','Do this now']}[line];
  if(claim){const c=mk('div',null,'ticket');c.append(mk('span','Your claim number'),mk('strong',claim[1]),mk('span','A person has it now'));out.append(c);card=null}
  else if(head){card=mk('div',null,'card '+head[0]);const h=mk('b');h.append(icon(head[0]),head[1]);card.append(h);out.append(card)}
  else if(line.startsWith('•')){const x=line.slice(1).trim(),un=/^I('m| am) not sure/.test(x),row=mk('div',null,'fact');row.append(icon(un?'ask':card?.classList.contains('alert')?'alert':'ok'),mk('span',x));(card??out).append(row)}
  else{card=null;const parts=line.match(/^(.*[.!]) ([^.!]*\?)$/);if(parts){out.append(mk('p',parts[1]),mk('p',parts[2],'q'))}else out.append(mk('p',line,line.endsWith('?')?'q':''))}}
 return out};
// A button to stop the moving picture. The choice is remembered.
const stop=document.createElement('button');stop.id='still';stop.type='button';let still=false;try{still=localStorage.getItem('stormdesk-still')==='1'}catch{}
const set=()=>{document.documentElement.classList.toggle('still',still);stop.textContent=still?'Play motion':'Stop motion'};
stop.onclick=()=>{still=!still;try{localStorage.setItem('stormdesk-still',still?'1':'0')}catch{}set()};hero.append(stop);set();scene({});
}

// Motion on every page: the title slides in, the picture has depth, and light follows the mouse along the panels.
{
const root=document.documentElement;root.classList.add('fresh');setTimeout(()=>root.classList.remove('fresh'),2500);
const quiet=()=>root.classList.contains('still')||matchMedia('(prefers-reduced-motion:reduce)').matches;
const title=document.querySelector('.say h2');if(title&&!title.children.length){const words=title.textContent.split(' ');title.replaceChildren(...words.flatMap((w,n)=>{const a=document.createElement('span'),b=document.createElement('i');a.className='word';b.textContent=w;b.style.setProperty('--n',n);a.append(b);return[a,' ']}))}
const hero=document.querySelector('.hero'),to={x:0,y:0},at={x:0,y:0};let going=false;
const move=()=>{at.x+=(to.x-at.x)*.07;at.y+=(to.y-at.y)*.07;hero.style.setProperty('--mx',at.x.toFixed(3));hero.style.setProperty('--my',at.y.toFixed(3));if(Math.abs(to.x-at.x)+Math.abs(to.y-at.y)>.004&&!quiet())requestAnimationFrame(move);else going=false};
addEventListener('pointermove',e=>{if(e.pointerType==='touch')return;const s=e.target.closest?.('section');if(s){const b=s.getBoundingClientRect();s.style.setProperty('--gx',e.clientX-b.left+'px');s.style.setProperty('--gy',e.clientY-b.top+'px')}
 if(scrollY>440||quiet())return;to.x=e.clientX/innerWidth*2-1;to.y=e.clientY/innerHeight*2-1;if(!going){going=true;requestAnimationFrame(move)}},{passive:true});
let due=false;addEventListener('scroll',()=>{if(due||quiet())return;due=true;requestAnimationFrame(()=>{due=false;hero.style.setProperty('--sy',Math.min(420,Math.max(0,scrollY)))})},{passive:true});
// Lists come in one by one.
const count=()=>{for(const q of ['.claim','.people li','#guess button','#examples button','#zips button'])document.querySelectorAll(q).forEach((x,i)=>x.style.setProperty('--i',i))};new MutationObserver(count).observe(document.querySelector('main'),{childList:true,subtree:true});count();
}
// Send a message and get every real step while it happens. The last line is the answer.
window.live=async(body,show)=>{const r=await fetch('/chat-message',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...body,live:true})});if(!r.ok)throw Error((await r.json()).error);
 const read=r.body.pipeThrough(new TextDecoderStream()).getReader();let rest='',answer=null;for(;;){const{value,done}=await read.read();if(done)break;rest+=value;const lines=rest.split('\n');rest=lines.pop();for(const l of lines){const d=JSON.parse(l);if(d.error)throw Error(d.error);if(d.answer)answer=d.answer;else await show(d)}}
 if(!answer)throw new TypeError('The answer did not arrive');return answer};
// If the online AI is on, people must know where their words go.
if(document.querySelector('#box,#phone'))fetch('/ai').then(r=>r.json()).then(a=>{const p=document.createElement('p'),more=document.createElement('a');p.className='soft online';p.textContent=a.online?`Use a made-up story, no real names or addresses. An online AI (${a.name}) reads the text. `:'Use a made-up story. The AI runs on this computer. ';more.href='/privacy';more.textContent='Where does the data go?';p.append(more);document.querySelector('#box,#phone').append(p)}).catch(()=>{});

// Staff pages: who is signed in, and the way out.
function signedOut(){location.href='/login?to='+location.pathname.slice(1)+location.hash}
async function signedIn(){const r=await fetch('/me');if(r.status===401){signedOut();return new Promise(()=>{})}const me=await r.json(),box=document.getElementById('me'),out=document.createElement('button');
 out.textContent='Sign out';out.onclick=async()=>{await fetch('/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).catch(()=>{});location.href='/login'};
 box.append('You are '+me.name);if(location.pathname!=='/map'){const m=document.createElement('a');m.href='/map';m.textContent='Map';box.append(m)}if(me.manager&&location.pathname!=='/team'){const a=document.createElement('a');a.href='/team';a.textContent='Team';box.append(a)}box.append(out);return me}
