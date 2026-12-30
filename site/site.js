// Rain behind the first part. It stops when it is off the screen, or if the visitor asked for less motion.
const c = document.getElementById('rain'), g = c.getContext('2d'), calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
let drops = [], seen = true, going = false;
function size() {
  c.width = c.clientWidth; c.height = c.clientHeight;
  drops = Array.from({ length: Math.min(170, c.width / 8) }, () => ({ x: Math.random() * c.width * 1.1, y: Math.random() * c.height, z: .4 + Math.random() }));
}
function rain() {
  if (!seen || document.hidden) { going = false; return; }
  g.clearRect(0, 0, c.width, c.height); g.strokeStyle = 'rgba(190,225,240,.24)';
  for (const d of drops) {
    d.y += 15 * d.z; d.x -= 2.2 * d.z; if (d.y > c.height) { d.y = -40; d.x = Math.random() * c.width * 1.1; }
    g.lineWidth = d.z; g.beginPath(); g.moveTo(d.x, d.y); g.lineTo(d.x - 4 * d.z, d.y + 28 * d.z); g.stroke();
  }
  requestAnimationFrame(rain);
}
const start = () => { if (!calm && !going) { going = true; rain(); } };
addEventListener('resize', size); size(); start(); document.addEventListener('visibilitychange', start);
new IntersectionObserver(e => { seen = e[0].isIntersecting; if (seen) start(); }).observe(c);

// The small game: put four callers in order. "level" is what the rules in claims.py say: 1 call now, 2 today, 3 next.
const CALLS = [
  { words: 'My carpet is wet.', who: 'Carl. He is the carpet.', level: 3, carl: true },
  { words: 'A tree is on the roof. We cannot sleep here.', who: 'Ana, with two children', level: 2 },
  { words: 'I smell smoke, and my dad is stuck upstairs.', who: 'No name yet', level: 1 },
  { words: 'Two windows broke. The house is okay.', who: 'Ben', level: 3 },
];
const LEVEL = ['', 'Call now', 'Today', 'Next'], ORDER = [1, 2, 3, 3];   // two callers share the last level, so either can go first
const list = document.getElementById('calls'), say = document.getElementById('say'), again = document.getElementById('again'), mouth = document.getElementById('mouth');
document.getElementById('hair').innerHTML = Array.from({ length: 12 }, (_, i) => `<path d="M${70 + i * 20} 50q${(i % 3 - 1) * 7} -16 ${i % 2 ? 6 : -6} -34M${70 + i * 20} 424v26"/>`).join('');
const face = happy => mouth.setAttribute('d', happy ? 'M140 230Q180 272 220 230' : 'M146 250Q180 224 214 250');
let picked = [];
function draw() {
  picked = []; again.hidden = true; face(true); say.textContent = 'Who do you help first?'; list.replaceChildren();
  for (const call of CALLS) {
    const li = document.createElement('li'), b = document.createElement('button'), n = document.createElement('i'), t = document.createElement('span'), s = document.createElement('small');
    b.type = 'button'; t.textContent = '“' + call.words + '”'; s.textContent = call.who; t.append(s); b.append(n, t); li.append(b); list.append(li);
    b.onclick = () => pick(call, b, n);
  }
}
function pick(call, b, n) {
  picked.push(call); n.textContent = picked.length; b.classList.add('in'); b.disabled = true;
  if (picked.length === 1) {
    say.textContent = call.level === 1 ? 'Yes. Somebody may be in danger, so the agent stops asking and says: call 911.'
      : call.carl ? 'Carl is very happy. The family with the smoke is not.' : 'They need help too. But look again: somebody smells smoke.';
    face(call.level === 1 || call.carl);
  } else if (picked.length < CALLS.length) say.textContent = 'And next?';
  else {
    const right = picked.filter((p, i) => p.level === ORDER[i]).length;
    [...list.querySelectorAll('button')].forEach((x, i) => { x.dataset.right = CALLS[i].level === ORDER[picked.indexOf(CALLS[i])] ? 'yes' : 'no'; x.querySelector('small').textContent = 'The rules say: ' + LEVEL[CALLS[i].level]; });
    say.textContent = right === 4 ? 'The same order as the rules. Even Carl agrees. He can wait.' : `${right} of 4 in the same place as the rules: first danger, then no safe place to sleep, then the rest.`;
    face(right === 4); again.hidden = false;
  }
}
again.onclick = () => { draw(); list.querySelector('button').focus(); };
draw();
