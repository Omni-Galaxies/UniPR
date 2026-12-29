(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const NS = 'http://www.w3.org/2000/svg';

  /* waveform drawn from the envelope of the sound file */
  function wave(box, key) {
    const s = window.SOUND[key], n = s.env.length, H = 100;
    const up = s.env.map((v, i) => `${i},${50 - Math.max(.8, v * 44)}`), dn = s.env.map((v, i) => `${i},${50 + Math.max(.8, v * 44)}`).reverse();
    box.querySelector('svg')?.remove();
    const g = document.createElementNS(NS, 'svg'); g.setAttribute('viewBox', `0 0 ${n - 1} ${H}`); g.setAttribute('preserveAspectRatio', 'none'); g.setAttribute('aria-hidden', 'true');
    const p = document.createElementNS(NS, 'path'); p.setAttribute('d', 'M' + up.join('L') + 'L' + dn.join('L') + 'Z'); g.append(p); box.prepend(g);
  }

  /* players: muted loop while in view, sound on request, one sound at a time */
  const players = [];
  class Player {
    constructor(el) {
      this.el = el; this.m = $('video,audio', el); this.btn = $('.play', el); this.wv = $('.wave', el); this.now = $('.now', el); this.silent = 'silent' in el.dataset; this.audio = this.m.tagName === 'AUDIO'; this.cbs = [];
      if (this.wv) { wave(this.wv, el.dataset.sound); this.wv.addEventListener('click', e => { const r = this.wv.getBoundingClientRect(); this.m.currentTime = (e.clientX - r.left) / r.width * this.dur(); this.paint(); }); }
      this.btn?.addEventListener('click', () => this.toggle());
      if (!this.audio) this.m.addEventListener('click', () => this.toggle());
      this.m.addEventListener('play', () => { this.label(); this.loop(); }); this.m.addEventListener('pause', () => this.label());
      this.label(); players.push(this);
    }
    dur() { return this.el.dataset.sound ? window.SOUND[this.el.dataset.sound].T : this.m.duration || 1; }
    label() {
      const loud = !this.m.paused && (!this.m.muted || this.silent); this.el.classList.toggle('on', loud);
      if (this.btn) this.btn.textContent = loud ? (this.silent || this.audio ? 'Pause' : 'Mute') : (this.silent || this.audio ? 'Play' : 'Play with sound');
    }
    toggle() {
      if (this.silent) return this.m.paused ? this.m.play() : (this.user = true, this.m.pause());
      if (this.audio) { if (!this.m.paused) return this.m.pause(); this.hush(); return this.m.play(); }
      if (this.m.muted || this.m.paused) { this.hush(); this.m.muted = false; this.m.currentTime = 0; this.m.play(); } else this.m.muted = true;
      this.label();
    }
    hush() { players.forEach(p => { if (p !== this && !p.silent) { if (p.audio) p.m.pause(); else p.m.muted = true; p.label(); } }); }
    paint() { const t = this.m.currentTime; if (this.now) this.now.style.left = Math.min(100, t / this.dur() * 100) + '%'; this.cbs.forEach(f => f(t)); }
    loop() { if (this.raf) return; const f = () => { this.paint(); this.raf = this.m.paused ? 0 : requestAnimationFrame(f); }; this.raf = requestAnimationFrame(f); }
  }
  $$('.player').forEach(e => { e.player = new Player(e); });
  const seen = new IntersectionObserver(es => es.forEach(e => {
    const p = e.target.player; if (p.audio) { if (!e.isIntersecting) p.m.pause(); return; }
    if (e.isIntersecting) { p.m.preload = 'auto'; if (!still && !p.user) p.m.play().catch(() => {}); } else { p.m.pause(); if (!p.silent) { p.m.muted = true; p.label(); } }
  }), { threshold: .35 });
  players.forEach(p => seen.observe(p.el));

  /* events that light up while their moment plays: data-at="t" data-for="seconds" */
  $$('[data-sync]').forEach(box => {
    const p = $(box.dataset.sync).player, L = $$('[data-at]', box);
    p.cbs.push(t => L.forEach(l => { const a = +l.dataset.at; l.classList.toggle('hit', t >= a && t < a + (+l.dataset.for || .5)); }));
  });
  /* readouts computed from the time and one number of the program */
  $$('[data-rate]').forEach(r => { $(r.dataset.of).player.cbs.push(t => { r.textContent = `${t.toFixed(1)} s, ${(t * r.dataset.rate).toFixed(1)} m`; }); });

  /* the two turns of the marble run */
  const demo = $('#demo');
  if (demo) {
    const T = [.8, 1.4, 2, 2.6, 3.2], F = { C5: '523.25', D5: '587.33', E5: '659.26', G5: '783.99', C6: '1046.50' };
    const N = { D1: ['C5', 'D5', 'E5', 'G5', 'C6'], D2: ['C5', 'E5', 'G5', 'E5', 'C5'] }, facts = $('#facts'), pl = $('#marble').player, mark = $('.rowmark', demo);
    const row = (n, i, cls, sign) => `<i>${sign}</i><span class="l ${cls}" ${cls === 'del' ? '' : `data-bar="${i}"`}>  (${i + 1}, "<b class="a">${n}</b>", ${F[n]}, ${T[i].toFixed(1)}),</span>`;
    let turn = 'D1', last = -1;
    function set(k) {
      turn = k; last = -1; const n = N[k], o = N.D1; let h = '<i>facts</i><span class="l">"bars": (</span>';
      if (k === 'D1') h += n.map((x, i) => row(x, i, '', '')).join('');
      else h += row(n[0], 0, '', '') + o.slice(1).map((x, i) => row(x, i + 1, 'del', '−')).join('') + n.slice(1).map((x, i) => row(x, i + 1, 'add', '+')).join('');
      facts.innerHTML = h + '<i></i><span class="l">),</span>';
      $$('.turns button', demo).forEach(b => b.setAttribute('aria-pressed', b.dataset.turn === k));
      $$('[data-img]', demo).forEach(im => { im.src = `media/${k}_${im.dataset.img}.webp`; });
      $$('.note', demo).forEach((e, i) => { e.textContent = n[i]; });
      $$('.wave .tick b', demo).forEach((e, i) => { e.textContent = n[i]; });
      const v = pl.m, t = v.currentTime, on = !v.paused; pl.el.dataset.sound = k; wave(pl.wv, k); v.poster = `media/${k}_poster.webp`; v.src = `media/${k}.mp4`; v.currentTime = t; if (on) v.play().catch(() => {});
      $('#prog-demo').dataset.program = k; demo.dispatchEvent(new CustomEvent('turn', { detail: k }));
    }
    pl.cbs.push(t => {
      let i = -1; T.forEach((a, j) => { if (t >= a && t < a + .5) i = j; }); if (i === last) return; last = i;
      $$('[data-bar]', demo).forEach(e => e.classList.toggle('hit', +e.dataset.bar === i)); $$('.note', demo).forEach((e, j) => e.classList.toggle('hit', j === i));
      mark.style.opacity = i < 0 ? 0 : 1; if (i >= 0) mark.style.top = (54.62 + 2.446 * i - 1.1) * demo.querySelector('.docbox img').clientHeight / 100 + 'px';
      demo.dispatchEvent(new CustomEvent('strike', { detail: i }));
    });
    $$('.turns button', demo).forEach(b => b.addEventListener('click', () => set(b.dataset.turn)));
    set('D1');
    addEventListener('load', () => ['a', 'b', 'doc'].forEach(x => { new Image().src = `media/D2_${x}.webp`; }));
  }

  /* full programs and enlarged images */
  const dlg = $('#dlg'), body = $('.body', dlg), title = $('.t', dlg);
  const open = (t, node) => { title.textContent = t; body.replaceChildren(node); dlg.showModal(); };
  $('.x', dlg).addEventListener('click', () => dlg.close());
  dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
  document.addEventListener('click', async e => {
    const b = e.target.closest('[data-program]'), z = e.target.closest('.zoom');
    if (b) { const pre = document.createElement('pre'); pre.tabIndex = 0; pre.textContent = 'Loading…'; open('Full program', pre); try { pre.textContent = await (await fetch(`programs/${b.dataset.program}.py`)).text(); } catch { pre.textContent = 'The program could not be loaded.'; } }
    else if (z) { const s = $('img', z), im = new Image(); im.src = s.src; im.alt = s.alt; open(s.alt, im); }
    else if (e.target.id === 'copy') { await navigator.clipboard.writeText($('#bib').textContent); e.target.textContent = 'Copied'; setTimeout(() => { e.target.textContent = 'Copy'; }, 1600); }
  });
})();
