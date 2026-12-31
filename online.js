// Only on the public website. This browser keeps the visitor's own copy of StormSense AI and sends it with every request. See online.py.
{
window.ONLINE={staff:{id:'staff@stormsense.example',password:'hurricane-desk-27'},customer:{id:'SD-1001',password:'hurricane-home-27'}};
const NAME='stormsense-copy',real=window.fetch.bind(window),last={};let memory='';
const API=/^\/(me|claims|prices|storm-texts|people|ontology|my-claims|first|ai|data|news|decide|chat-message|log(in|out)|customer-(new|login|logout)|take|next|approve|quote)(\?|$)/;
const get=()=>{try{return localStorage.getItem(NAME)||memory}catch{return memory}},put=v=>{memory=v;try{localStorage.setItem(NAME,v)}catch{}};
// One change at a time, also when the chat and the staff page are open in two tabs.
const inLine=(alone,f)=>navigator.locks?navigator.locks.request(NAME,{mode:alone?'exclusive':'shared'},f):f();
const plain=(status,body)=>new Response(status===204?null:body,{status,headers:{'Content-Type':'application/json'}});
async function go(path,method,body,ok){const state=get(),old=last[path];
 if(method==='GET'&&old&&old.state===state&&Date.now()-old.at<45000)return ok(plain(200,old.body)); // nothing changed since the last time
 const r=await real('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({path,method,body,state})});
 if(!r.ok||!r.body){let words='The website is busy. Please try again in a moment.';try{words=(await r.json()).error||words}catch{}return ok(plain(r.status===200?500:r.status,JSON.stringify({error:words})))}
 const read=r.body.pipeThrough(new TextDecoderStream()).getReader(),text=new TextEncoder();let rest='',live=null,done=false;
 const line=l=>{if(!l.trim())return;const d=JSON.parse(l);if(!d.end){if(!live)ok(new Response(new ReadableStream({start(c){live=c}}),{headers:{'Content-Type':'application/x-ndjson'}}));live.enqueue(text.encode(l+'\n'));return}
  done=true;if(d.end.state)put(d.end.state);if(live){if(d.end.status!==200)live.enqueue(text.encode(d.end.body+'\n'));live.close();return}
  if(method==='GET'&&d.end.status===200)last[path]={state:get(),body:d.end.body,at:Date.now()};ok(plain(d.end.status,d.end.body))};
 try{for(;;){const{value,done:over}=await read.read();if(over)break;rest+=value;const all=rest.split('\n');rest=all.pop();all.forEach(line)}line(rest);if(!done)throw new TypeError('The answer did not arrive')}
 catch(e){if(live&&!done)live.error(e);throw e}}
window.fetch=(url,o={})=>{if(typeof url!=='string'||!API.test(url))return real(url,o);const method=o.method||'GET';
 return new Promise((ok,no)=>{Promise.resolve(inLine(method!=='GET'||!get(),()=>go(url,method,o.body?JSON.parse(o.body):null,ok))).catch(no)})};

const mk=(t,x)=>{const e=document.createElement(t);if(x)e.textContent=x;return e},head=document.querySelector('header'),bar=mk('div'),again=mk('button','Start over');
const home=head.querySelector('h1'),link=mk('a');link.href='/';link.append(...home.childNodes);home.append(link);
bar.className='yours';bar.append(mk('p','This is your own private copy. The insurer and the families are made up.'),again);document.querySelector("main").after(bar);
again.type='button';again.onclick=()=>{if(!confirm('Delete everything you did here and start with a new copy?'))return;memory='';try{localStorage.removeItem(NAME);localStorage.removeItem('stormdesk-chat')}catch{}location.reload()};
}
