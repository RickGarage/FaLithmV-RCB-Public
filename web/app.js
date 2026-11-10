'use strict';
/* FaLithmV console — 1 console · 2 neurons · 3 orb */
const $ = s => document.querySelector(s);
const el = (tag, cls, txt) => { const n = document.createElement(tag); if (cls) n.className = cls; if (txt != null) n.textContent = txt; return n; };

const state = { busy: false };

const clock = () => { const d = new Date(); return [d.getHours(), d.getMinutes(), d.getSeconds()].map(n => String(n).padStart(2, '0')).join(':'); };

/* ======================================================= 1 · console */
const log = $('#log'), jump = $('#jump'), input = $('#input'), form = $('#form');
let stick = true;

const nearBottom = () => log.scrollHeight - log.scrollTop - log.clientHeight < 72;
log.addEventListener('scroll', () => { stick = nearBottom(); jump.hidden = stick; });
jump.addEventListener('click', () => { stick = true; jump.hidden = true; log.scrollTop = log.scrollHeight; });
function scrollDown() { if (stick) log.scrollTop = log.scrollHeight; }

function addUser(text) {
  const m = el('div', 'msg user');
  m.append(el('span', 't', clock()), el('span', 'txt', text));
  log.append(m); stick = true; scrollDown();
  return m;
}

function addPending() {
  const m = el('div', 'msg bot');
  const head = el('div', 'bhead');
  const badge = el('span', 'badge run', 'RUN');
  const runs = el('span', 'meta', 'dispatching…');
  head.append(badge, runs);
  const body = el('div', 'bbody');
  body.append(el('span', '', 'thinking'), el('span', 'dots'));
  const steps = el('div', 'steps');
  m.append(head, body, steps);
  log.append(m); stick = true; scrollDown();
  return { node: m, badge, runs, body, steps };
}

function finish(p, r) {
  const st = r.status || 'ok';
  const badge = el('span', 'badge ' + (st === 'ok' ? 'ok' : st === 'partial' ? 'warn' : 'bad'),
                   st === 'ok' ? 'OK' : st === 'partial' ? 'PARTIAL' : 'NO ANSWER');
  const head = el('div', 'bhead');
  head.append(badge);
  if (r.Algorithm != null) { const a = el('span', 'meta'); a.innerHTML = 'A<b>' + r.Algorithm + '</b>'; head.append(a); }
  if (r.algorithm_name) head.append(el('span', 'meta', '· ' + r.algorithm_name));
  head.append(el('span', 'sep', '·'), el('span', 'meta', 'conf ' + (r.confidence ?? 0).toFixed(3)));
  const ms = (r.time?.total_ms ?? 0) / 1000;
  head.append(el('span', 'sep', '·'), el('span', 'meta', ms.toFixed(2) + 's'));
  if (r.search) head.append(el('span', 'sep', '·'), el('span', 'meta', `${r.search.pages_read} pages`));

  const body = el('div', 'bbody', r.response || '');
  const frag = document.createDocumentFragment();
  if (r.search?.queries?.length) frag.append(el('span', null, 'q: ' + r.search.queries.join('  ·  ')));
  if (r.sources?.length) {
    r.sources.slice(0, 6).forEach(s => {
      const a = el('a', null, s.domain || s.title || s.url);
      a.href = s.url; a.target = '_blank'; a.rel = 'noreferrer';
      frag.append(a);
    });
  }
  const srcs = el('div', 'srcs'); srcs.append(frag);

  p.node.className = 'msg bot' + (st === 'ok' ? '' : ' bad');
  p.node.replaceChildren(head, body, srcs);
  $('#latency').textContent = ms.toFixed(2) + 's · ' + (r.Algorithm != null ? 'A' + r.Algorithm : '—');
  scrollDown();
}

function fail(p, msg) {
  const head = el('div', 'bhead');
  head.append(el('span', 'badge bad', 'ERROR'), el('span', 'meta', msg));
  p.node.className = 'msg bot bad';
  p.node.replaceChildren(head);
}

/* ======================================================= 2 · neurons */
const NM = {
  root: $('#neurons'), map: new Map(),
  build(list) {
    this.root.replaceChildren();
    this.map.clear();
    for (const a of list) {
      const n = el('div', 'nitem'); n.dataset.n = a.number;
      const line = el('span', 'nid', 'A' + a.number);
      const dot = el('span', 'ndot');
      const name = el('span', 'nname', a.name); name.title = a.description || a.name;
      const score = el('span', 'nscore'); score.append(el('i'));
      const st = el('span', 'nstate', 'idle');
      const id = el('span', 'nid', String(a.number).padStart(2, '0'));
      n.append(line, dot, id, name, score, st);
      n.title = a.description || a.name;
      this.root.append(n);
      this.map.set(a.number, { n, dot, name, bar: score.firstElementChild, st, state: 'idle' });
    }
    $('#algonote').textContent = list.length + ' nodes';
  },
  clear() {
    for (const it of this.map.values()) {
      it.n.className = 'nitem'; it.st.textContent = 'idle';
      it.bar.style.width = '0%';
    }
    this.root.scrollTop = 0;
  },
  follow(n) {                       // الگوریتمِ در حال اجرا همیشه دیده می‌شود
    const it = this.map.get(n); if (!it) return;
    const root = this.root, box = it.n.getBoundingClientRect(), rb = root.getBoundingClientRect();
    let target = root.scrollTop;
    if (box.top < rb.top + 6) target -= (rb.top - box.top) - 10;
    else if (box.bottom > rb.bottom - 6) target += (box.bottom - rb.bottom) + 10;
    else return;
    root.scrollTop = Math.max(0, Math.min(target, root.scrollHeight - root.clientHeight));
  },
  candidates(items) {
    for (const it of this.map.values()) { it.n.className = 'nitem'; it.st.textContent = 'idle'; it.bar.style.width = '0%'; }
    for (const c of items) {
      const it = this.map.get(c.number); if (!it) continue;
      it.n.className = 'nitem cand';
      it.st.textContent = 'cand';
      it.bar.style.width = Math.max(6, Math.min(100, c.score * 100)) + '%';
    }
  },
  run(n, name) {
    for (const it of this.map.values())
      if (it.n.classList.contains('run')) { it.n.className = 'nitem cand'; it.st.textContent = 'cand'; }
    const it = this.map.get(n); if (!it) return;
    it.n.className = 'nitem run'; it.st.textContent = 'run'; it.bar.style.width = '100%';
    this.follow(n);
    $('#algonote').textContent = 'running A' + n;
  },
  chosen(n, status) {
    for (const it of this.map.values()) {
      if (it.n.classList.contains('run') || it.n.classList.contains('cand')) {
        it.n.className = 'nitem lose'; it.st.textContent = 'drop';
      }
    }
    const it = this.map.get(n);
    if (it) { it.n.className = 'nitem win'; it.st.textContent = status === 'ok' ? 'win' : 'weak'; this.follow(n); }
    $('#algonote').textContent = n ? 'A' + n + ' ' + (status === 'ok' ? 'resolved' : 'weak') : 'no winner';
  },
  settle() {
    for (const it of this.map.values()) {
      if (it.n.classList.contains('win')) { it.n.className = 'nitem settled'; it.st.textContent = 'last'; }
      else if (it.n.classList.contains('lose')) { it.n.className = 'nitem'; it.st.textContent = 'idle'; it.bar.style.width = '0%'; }
      else if (it.n.classList.contains('cand') || it.n.classList.contains('run')) { it.n.className = 'nitem'; it.st.textContent = 'idle'; }
    }
  },
};

/* ======================================================= 3 · orb */
function createOrb(cv) {
  const cx = cv.getContext('2d');
  let W = 1, H = 1, dpr = 1, R = 90;
  const N = 132, cells = [];
  for (let i = 0; i < N; i++)
    cells.push({ a: i / N * Math.PI * 2, r: 0, v: 0, heat: .14, mode: 'home', fade: 1,
                 delay: 0, ang: 0, av: 0, rt: 0, ph: Math.random() * 6.28 });
  const dust = [];
  for (let i = 0; i < 90; i++)
    dust.push({ x: Math.random(), y: Math.random(), z: .3 + Math.random() * .7, tw: Math.random() * 6.28 });
  const shards = [];
  const orbs = [0, 2.1, 4.2].map(a => ({ a, rp: 1.32 + Math.random() * .35 }));

  let rot = -.5, dir = 1, speed = .17, tSpeed = .17;
  let energy = .1, tEnergy = .1, conf = 0, phase = 'idle', after = 0, breath = 0, thinkT = 0;
  let last = performance.now();

  function resize() {
    const rc = cv.getBoundingClientRect();
    dpr = Math.min(2, window.devicePixelRatio || 1);
    W = Math.max(1, rc.width); H = Math.max(1, rc.height);
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    R = Math.min(W, H) * .30;
  }

  function spawnShard(ang, rr) {
    const s = .8 + Math.random() * 2.2;
    shards.push({ x: Math.cos(ang) * rr, y: Math.sin(ang) * rr,
                  vx: Math.cos(ang) * (40 + Math.random() * 190) + (Math.random() - .5) * 60,
                  vy: Math.sin(ang) * (40 + Math.random() * 190) + (Math.random() - .5) * 60,
                  life: 1, s, rot: Math.random() * 6.28, vr: (Math.random() - .5) * 6 });
  }

  function launch(c, str) {          // یک پیکسل از حلقه آزاد می‌شود
    c.mode = 'out'; c.v = (80 + Math.random() * 230) * str;
    c.heat = 1; c.fade = 1; c.delay = .1 + Math.random() * .4;
    c.ang = 0; c.av = 0;
    if (Math.random() < .45) spawnShard(c.a, R);
  }

  function burst(str) {
    for (const c of cells) {
      if (Math.random() < .3) continue;       // بخشی سرِ جایش می‌ماند
      launch(c, str);
    }
  }

  const api = {
    start() {
      phase = 'think'; conf = 0; after = 0; thinkT = .3;
      dir = Math.random() < .5 ? 1 : -1;
      tSpeed = 1.9; speed = Math.max(speed, .6);
      tEnergy = 1; burst(1);
    },
    kick() {
      if (Math.random() < .5) dir = -dir;
      speed = Math.min(3.4, speed + .5);
      tEnergy = Math.min(1, tEnergy + .12);
      if (Math.random() < .35) spawnShard(Math.random() * 6.28, R * .96);
    },
    setConf(c) { conf = c; },
    result(status, c) {
      conf = c; phase = 'after'; after = 0;
      dir = -dir; tSpeed = status === 'ok' ? 1.25 : .8;
      tEnergy = status === 'ok' ? .92 : .4;
      for (const c2 of cells)                 // جواب آمد → همه سرِ جایشان برمی‌گردند
        if (c2.mode !== 'home') { c2.mode = 'back'; c2.av = 0; c2.v = -Math.abs(c2.v) * .5 - 40; }
      for (let i = 0; i < 26; i++) spawnShard(Math.random() * 6.28, R);
    },
    idle() {
      phase = 'idle'; tSpeed = .17; tEnergy = .12;
      for (const c of cells) if (c.mode !== 'home') { c.mode = 'back'; c.av = 0; c.v = -40; }
    },
    resize,
  };

  function heatColor(h, a) {
    // cold ash -> ember red
    const r = Math.round(58 + 197 * h), g = Math.round(44 + 40 * h), b = Math.round(46 + 25 * h);
    return `rgba(${r},${g},${b},${a})`;
  }

  function frame(now) {
    const dt = Math.min(.05, (now - last) / 1000); last = now;

    breath += dt;

    if (phase === 'after') { after += dt; if (after > 2.3) api.idle(); }
    speed += (tSpeed - speed) * Math.min(1, dt * 2.6);
    if (phase === 'idle' && speed < tSpeed) speed = tSpeed;
    energy += (tEnergy - energy) * Math.min(1, dt * 2.2);
    rot += speed * dir * dt;

    const cxp = W / 2, cyp = H / 2;
    const coreR = R * .52;

    /* --- background --- */
    cx.fillStyle = '#060807'; cx.fillRect(0, 0, W, H);
    const bg = cx.createRadialGradient(cxp, cyp, 0, cxp, cyp, Math.max(W, H) * .7);
    bg.addColorStop(0, `rgba(30,10,12,${.20 + energy * .28})`);
    bg.addColorStop(.55, 'rgba(10,14,12,.10)');
    bg.addColorStop(1, 'rgba(0,0,0,0)');
    cx.fillStyle = bg; cx.fillRect(0, 0, W, H);

    cx.strokeStyle = 'rgba(120,170,150,.045)'; cx.lineWidth = 1;
    cx.beginPath();
    for (let x = (W % 34) / 2; x < W; x += 34) { cx.moveTo(x + .5, 0); cx.lineTo(x + .5, H); }
    for (let y = (H % 34) / 2; y < H; y += 34) { cx.moveTo(0, y + .5); cx.lineTo(W, y + .5); }
    cx.stroke();

    for (const d of dust) {
      const tw = .35 + .65 * Math.abs(Math.sin(breath * .8 + d.tw));
      cx.fillStyle = `rgba(150,215,185,${(.10 + .16 * d.z) * tw})`;
      cx.fillRect(d.x * W, d.y * H, d.z * 1.6, d.z * 1.6);
    }

    /* --- physics --- */
    const targetHeat = phase === 'idle' ? .13 : .34;
    if (phase === 'think') {          // تا جواب نیامده حلقه نفس می‌کشد
      thinkT -= dt;
      if (thinkT <= 0) {
        thinkT = .4 + Math.random() * .55;
        const home = cells.filter(c => c.mode === 'home');
        if (home.length > 30) launch(home[(Math.random() * home.length) | 0], .7);
        const free = cells.filter(c => c.mode === 'orbit');
        if (free.length > 30 && Math.random() < .75) {
          const c = free[(Math.random() * free.length) | 0];
          c.mode = 'back'; c.av = 0; c.v = -60;   // بعضی‌ها برمی‌گردند
        }
      }
    }
    for (const c of cells) {
      if (c.mode === 'out') {
        c.delay -= dt;
        c.r += c.v * dt;
        c.v -= 70 * dt;
        if (c.v <= 45 || c.delay <= 0) {           // به مدار می‌رود و دور کره می‌چرخد
          c.mode = 'orbit';
          c.av = (Math.random() < .5 ? -1 : 1) * (.4 + Math.random() * 1.3);
          c.rt = Math.max(c.r, R * (.16 + Math.random() * .8));
        }
        if (c.r > R * 2.4) c.r = R * 2.4;
      } else if (c.mode === 'orbit') {
        c.ang += c.av * dt;
        c.r += ((c.rt + Math.sin(breath * 1.3 + c.ph) * 12) - c.r) * Math.min(1, dt * 2.4);
      } else if (c.mode === 'back') {
        c.v += (-c.r) * 34 * dt; c.v *= Math.max(0, 1 - 3.4 * dt);
        c.r += c.v * dt;
        c.ang += (0 - c.ang) * Math.min(1, dt * 2.4);   // آرام به جای خودش می‌نشیند
        if (Math.abs(c.r) < 2.5 && Math.abs(c.v) < 16) {
          c.mode = 'home'; c.r = 0; c.v = 0; c.ang = 0; c.av = 0; c.heat = targetHeat;
        }
      }
      const th = c.mode === 'home' ? targetHeat : Math.max(c.heat, .55);
      c.heat += (th - c.heat) * Math.min(1, dt * 5);
    }

    /* --- ring segments (only between cells still at home) --- */
    cx.lineWidth = 1.4;
    for (let i = 0; i < N; i++) {
      const a = cells[i], b = cells[(i + 1) % N];
      if (a.mode !== 'home' || b.mode !== 'home') continue;
      const ra = R + a.r, rb = R + b.r;
      const aa = a.a + rot, bb = b.a + rot;
      cx.strokeStyle = `rgba(150,52,60,${.20 + energy * .35})`;
      cx.beginPath();
      cx.moveTo(cxp + Math.cos(aa) * ra, cyp + Math.sin(aa) * ra);
      cx.lineTo(cxp + Math.cos(bb) * rb, cyp + Math.sin(bb) * rb);
      cx.stroke();
    }

    /* --- pixel cells --- */
    for (const c of cells) {
      const ang = c.a + rot + c.ang, rr = R + c.r;
      const x = cxp + Math.cos(ang) * rr, y = cyp + Math.sin(ang) * rr;
      const s = 2.4 + c.heat * 3.4;
      cx.globalAlpha = (.22 + .78 * c.heat) * Math.max(0, Math.min(1, c.fade));
      cx.fillStyle = heatColor(c.heat, 1);
      cx.fillRect(x - s / 2, y - s / 2, s, s);
      if (c.heat > .55) {
        cx.globalAlpha = .18 * c.heat * c.fade;
        cx.fillRect(x - s, y - s, s * 2, s * 2);
      }
      cx.globalAlpha = 1;
    }

    /* --- confidence arc --- */
    if (conf > 0) {
      cx.strokeStyle = 'rgba(255,47,61,.85)'; cx.lineWidth = 2.5;
      cx.lineCap = 'round';
      cx.beginPath();
      cx.arc(cxp, cyp, coreR + 14, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * conf);
      cx.stroke();
      cx.lineCap = 'butt';
    }

    /* --- core sphere --- */
    cx.save();
    cx.shadowColor = 'rgba(255,47,61,.55)'; cx.shadowBlur = 26 + energy * 60;
    const g = cx.createRadialGradient(cxp - coreR * .38, cyp - coreR * .42, coreR * .06, cxp, cyp, coreR);
    g.addColorStop(0, `rgba(255,214,216,${.75 + energy * .25})`);
    g.addColorStop(.24, `rgba(255,96,105,${.85})`);
    g.addColorStop(.62, `rgba(196,22,36,1)`);
    g.addColorStop(1, `rgba(52,4,10,1)`);
    cx.fillStyle = g;
    cx.beginPath(); cx.arc(cxp, cyp, coreR, 0, 6.2832); cx.fill();
    cx.restore();

    // surface speckle for a physical look
    cx.save();
    cx.beginPath(); cx.arc(cxp, cyp, coreR, 0, 6.2832); cx.clip();
    for (let i = 0; i < 26; i++) {
      const a = i * 2.39996 + rot * .35, rr = coreR * (.25 + ((i * 37) % 100) / 160);
      const x = cxp + Math.cos(a) * rr, y = cyp + Math.sin(a) * rr * .96;
      cx.fillStyle = `rgba(0,0,0,${.10 + .16 * energy})`;
      cx.fillRect(x, y, 3 + (i % 4), 2 + (i % 3));
      cx.fillStyle = `rgba(255,160,165,${.10 + .3 * energy * (i % 3 === 0 ? 1 : .3)})`;
      cx.fillRect(x - 2, y - 2, 2, 2);
    }
    // rim light
    cx.strokeStyle = `rgba(255,140,148,${.35 + energy * .4})`; cx.lineWidth = 1.2;
    cx.beginPath(); cx.arc(cxp, cyp, coreR - .6, 0, 6.2832); cx.stroke();
    cx.restore();

    // hot glow inside when busy
    cx.globalCompositeOperation = 'lighter';
    const gg = cx.createRadialGradient(cxp, cyp, 0, cxp, cyp, coreR * (1.1 + energy * .9));
    gg.addColorStop(0, `rgba(255,60,72,${.20 * energy})`);
    gg.addColorStop(1, 'rgba(255,40,50,0)');
    cx.fillStyle = gg; cx.beginPath(); cx.arc(cxp, cyp, coreR * 2, 0, 6.2832); cx.fill();
    cx.globalCompositeOperation = 'source-over';

    /* --- orbiting probes --- */
    for (const o of orbs) {
      const a = o.a + rot * 1.7;
      const x = cxp + Math.cos(a) * R * o.rp, y = cyp + Math.sin(a) * R * o.rp * .84;
      cx.fillStyle = `rgba(255,120,128,${.5 + energy * .5})`;
      cx.fillRect(x - 2, y - 2, 4, 4);
      cx.globalAlpha = .25; cx.fillStyle = 'rgba(255,60,72,1)';
      cx.fillRect(x - 4, y - 4, 8, 8); cx.globalAlpha = 1;
    }

    /* --- shards --- */
    for (let i = shards.length - 1; i >= 0; i--) {
      const s = shards[i];
      s.x += s.vx * dt; s.y += s.vy * dt;
      s.vx *= (1 - 1.6 * dt); s.vy *= (1 - 1.6 * dt);
      s.rot += s.vr * dt; s.life -= dt * .85;
      if (s.life <= 0) { shards.splice(i, 1); continue; }
      cx.save();
      cx.translate(cxp + s.x, cyp + s.y); cx.rotate(s.rot);
      cx.globalAlpha = Math.max(0, s.life) * .9;
      cx.fillStyle = heatColor(Math.min(1, s.life), 1);
      cx.fillRect(-s.s / 2, -s.s / 2, s.s, s.s);
      cx.restore();
      cx.globalAlpha = 1;
    }

    requestAnimationFrame(frame);
  }

  requestAnimationFrame(t => { last = t; frame(t); });
  return api;
}

const orb = createOrb($('#orb'));
new ResizeObserver(() => orb.resize()).observe($('.orbwrap'));
orb.resize();

/* ======================================================= stream */
async function ask(text) {
  state.busy = true;
  $('#send').disabled = true; input.disabled = true;
  $('#st-led').className = 'led busy';
  NM.clear();
  const pending = addPending();
  orb.start();
  $('#orbtitle').textContent = 'ANALYZING';
  $('#orbnote').textContent = 'BUSY';
  const t0 = performance.now();
  let runs = [], winner = null;

  try {
    const res = await fetch('/ask/stream', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                             body: JSON.stringify({ text }) });
    if (!res.ok || !res.body) throw new Error('HTTP ' + res.status);
    const rd = res.body.getReader(), dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { done, value } = await rd.read(); if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf('\n\n')) >= 0) {
        const chunk = buf.slice(0, i); buf = buf.slice(i + 2);
        const line = chunk.split('\n').find(l => l.startsWith('data: '));
        if (!line) continue;
        let ev; try { ev = JSON.parse(line.slice(6)); } catch { continue; }
        handle(ev, { pending, t0, runs, setWinner: n => winner = n });
      }
    }
  } catch (e) {
    fail(pending, String(e.message || e));
  }

  $('#st-led').className = 'led on';
  $('#send').disabled = false; input.disabled = false;
  input.focus();
  state.busy = false;
}

function handle(ev, H) {
  switch (ev.type) {
    case 'start':
      break;

    case 'trace':
      break;                       // لاگ داخلی هسته نمایش داده نمی‌شود

    case 'candidates':
      NM.candidates(ev.items);
      if (H.pending) H.pending.runs.textContent = ev.items.length ? 'scoring ' + ev.items.length + ' nodes' : 'no candidate';
      break;

    case 'run':
      NM.run(ev.number, ev.name);
      H.runs.push(ev.number);
      if (H.pending) H.pending.runs.innerHTML = 'run ' + H.runs.map(n => '<b>A' + n + '</b>').join(' \u2192 ');
      $('#orbtitle').textContent = 'A' + ev.number;
      orb.kick();
      break;

    case 'search':
      if (H.pending) H.pending.steps.textContent = 'searching: ' + ev.query;
      $('#orbsub').textContent = 'search: ' + ev.query;
      orb.kick();
      break;

    case 'page':
      if (H.pending) H.pending.steps.textContent = 'reading ' + ev.domain;
      $('#orbsub').textContent = 'reading ' + ev.domain;
      orb.kick();
      break;

    case 'probe':
      orb.setConf(ev.confidence || 0);
      if (H.pending) H.pending.steps.textContent = 'confidence ' + (ev.confidence ?? 0).toFixed(3);
      $('#orbsub').textContent = 'confidence ' + (ev.confidence ?? 0).toFixed(3);
      break;

    case 'chosen':
      NM.chosen(ev.number, ev.status);
      H.setWinner(ev.number);
      if (H.pending) H.pending.steps.textContent = ev.number ? 'selected A' + ev.number : 'no candidate';
      break;

    case 'result': {
      const r = ev.data;
      finish(H.pending, r);
      NM.settle();
      orb.result(r.status, r.confidence || 0);
      $('#orbtitle').textContent = r.status === 'ok' ? 'RESOLVED' : r.status === 'partial' ? 'PARTIAL' : 'NO ANSWER';
      $('#orbsub').textContent = (r.Algorithm != null ? 'A' + r.Algorithm : '—') + ' · ' + (r.confidence ?? 0).toFixed(3);
      $('#orbnote').textContent = r.status === 'ok' ? 'OK' : r.status.toUpperCase();
      const ms = (performance.now() - H.t0) / 1000;
      if (r.learned?.db) {
        const d = r.learned.db;
        $('#st-kb').textContent = `${d.documents} DOCS · ${d.chunks} CHUNKS · ${d.facts} FACTS`;
      }
      dispatch(r, H.runs, ms);
      break;
    }

    case 'error':
      break;
  }
}

function dispatch(r, tried, ms) {
  const ok = r.status === 'ok';
  const st = $('#d-status');
  st.textContent = ok ? 'OK' : r.status === 'partial' ? 'PARTIAL' : 'NO ANSWER';
  st.className = ok ? 'ok' : r.status === 'partial' ? 'warn' : 'bad';
  $('#d-win').textContent = r.Algorithm != null ? 'A' + r.Algorithm + ' · ' + r.algorithm_name : '—';
  $('#d-tried').textContent = (tried && tried.length ? tried : (r.algorithms_used || [])).map(n => 'A' + n).join(' → ') || '—';
  const c = r.confidence ?? 0;
  $('#d-conf').textContent = c.toFixed(3);
  $('#d-bar').style.width = Math.round(c * 100) + '%';
  $('#d-time').textContent = ((r.time?.total_ms ?? ms * 1000) / 1000).toFixed(2) + ' s';
  $('#d-pages').textContent = (r.search?.pages_read ?? 0) + ' / ' + (r.search?.results_seen ?? 0);
  const doms = [...new Set((r.sources || []).map(x => x.domain || x.url))];
  $('#d-src').textContent = doms.length ? doms.slice(0, 4).join(', ') + (doms.length > 4 ? ' +' + (doms.length - 4) : '') : '—';
}

/* ======================================================= wiring */
window.addEventListener('error', e => console.error('js error', e.message, e.filename, e.lineno));
window.addEventListener('unhandledrejection', e => console.error('unhandled', e.reason));

form.addEventListener('submit', e => {
  e.preventDefault();
  const t = input.value.trim();
  if (!t || state.busy) return;
  input.value = '';
  addUser(t);
  ask(t);
});
document.querySelectorAll('.hint').forEach(b => b.addEventListener('click', () => {
  if (state.busy) return;
  input.value = b.dataset.q; form.requestSubmit();
}));
document.addEventListener('keydown', e => { if (e.key === '/' && document.activeElement !== input) { e.preventDefault(); input.focus(); } });

setInterval(() => { $('#st-clock').textContent = clock(); }, 1000);
$('#st-clock').textContent = clock();

(async function boot() {
  try {
    const list = await (await fetch('/api/algorithms')).json();
    NM.build(list);
    $('#st-algos').textContent = list.length + ' ALGOS';
  } catch (e) {
    console.error('cannot load algorithms', e);
  }
  $('#st-led').className = 'led on';
  const q = new URLSearchParams(location.search).get('q');     // deep link: /?q=...
  if (q) setTimeout(() => { input.value = q; form.requestSubmit(); }, 350);
})();
