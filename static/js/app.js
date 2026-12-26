/* 3DECOR — progressive enhancement for server-rendered pages. Every page works without it. */
{
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
/* same rule as projects/formatting.py: 4,250 without .00 and 4,250.50 with its piasters */
const cents = v => Math.round((+v || 0) * 100) / 100;
const F = v => { const c = Math.abs(cents(v)), d = Number.isInteger(c) ? 0 : 2; return c.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }); };
const S = v => (cents(v) < 0 ? '−' : '+') + F(v);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const toNum = s => +String(s || '').replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[^\d.]/g, '') || 0;

/* ---------- the 3D apartment: finished part grows from the right; the cut keeps the logo's 19° slope ---------- */
function cutAt(g, lo, hi, asp) {
  const x = hi - (hi - lo) * g / 100, s = Math.tan(19 * Math.PI / 180) / asp * 50;
  return { x, s, cp: `polygon(${x + s}% 0,140% 0,140% 100%,${x - s}% 100%)`, rp: `polygon(-40% 0,${x + s}% 0,${x - s}% 100%,-40% 100%)` };
}
function setHouse(h, g) {
  if (!h) return;
  const c = cutAt(g, 8, 96, 4 / 3);
  const done = $('.m.done', h), raw = $('.m.raw', h), ln = $('.cut polygon', h);
  if (done) done.style.clipPath = c.cp;
  if (raw) raw.style.clipPath = c.rp;
  if (ln) { ln.setAttribute('points', `${c.s * 4 - 1},0 ${c.s * 4 + 1},0 ${-c.s * 4 + 1},300 ${-c.s * 4 - 1},300`); ln.style.transform = `translateX(${c.x * 4}px)`; }
  h.setAttribute('aria-label', `مجسم الشقة، نسبة التنفيذ ${Math.round(g)}%`);
}
$$('.house[data-g]').forEach(h => setHouse(h, +h.dataset.g));

/* ---------- dashboard: choose a project in the strip ---------- */
const stripData = $('#strip-data');
if (stripData) {
  const P = JSON.parse(stripData.textContent);
  const pick = $('#pick'), house = $('#home-house');
  const pickHTML = p => `<div><h2>${esc(p.name)}</h2><span class="lab">اكتمل <bdi dir="ltr">${p.progress}%</bdi>${p.stage ? '، والآن ' + esc(p.stage) : ''} · ${esc(p.status)}</span></div>
    <div class="trio"><div class="lab">محصّل<span class="f" style="color:#fff"><bdi dir="ltr">${F(p.collected)}</bdi></span></div>
    <div class="lab">مصروف<span class="f" style="color:#fff"><bdi dir="ltr">${F(p.spent)}</bdi></span></div>
    <div class="lab">الرصيد<span class="f ${p.net < 0 ? 'neg' : ''}" ${p.net < 0 ? '' : 'style="color:#fff"'}><bdi dir="ltr">${S(p.net)}</bdi></span></div></div>
    <div class="acts"><a class="btn pri" href="${p.url}">افتح المشروع</a><button class="btn sec" type="button" data-add="out" data-p="${p.id}">سجّل مصروفًا</button><button class="btn sec" type="button" data-add="in" data-p="${p.id}">سجّل دفعة</button></div>`;
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-sel]');
    if (!b) return;
    const p = P.find(x => x.id == b.dataset.sel);
    if (!p) return;
    pick.innerHTML = pickHTML(p);
    if (house) {
      $('.m.raw', house).style.setProperty('--img', `url("${p.raw}")`);
      $('.m.done', house).style.setProperty('--img', `url("${p.done}")`);
      house.classList.toggle('mir', !!p.mirror);
      setHouse(house, p.progress);
    }
    $$('[data-sel]').forEach(x => x.setAttribute('aria-pressed', x === b));
  });
}

/* ---------- chart readout ---------- */
function showMo(b) {
  $$('.mo').forEach(x => x.classList.toggle('on', x === b));
  const r = $('#read');
  if (r) r.innerHTML = `<b>${esc(b.dataset.label)}</b>: محصّل <bdi dir="ltr">${F(b.dataset.in)}</bdi>، مصروف <bdi dir="ltr">${F(b.dataset.out)}</bdi>، الفرق <bdi dir="ltr">${S(b.dataset.in - b.dataset.out)}</bdi>`;
}
document.addEventListener('pointerover', e => { const b = e.target.closest && e.target.closest('.mo'); if (b) showMo(b); });
document.addEventListener('focusin', e => { const b = e.target.closest && e.target.closest('.mo'); if (b) showMo(b); });

/* ---------- project page: drag to preview progress, then save ---------- */
const wipe = $('[data-wipe="project"]');
if (wipe) {
  const h = $('#project-house'), save = $('#progress-save'), out = $('#progress-out'), orig = +wipe.value;
  wipe.addEventListener('input', () => {
    h.classList.add('live'); setHouse(h, +wipe.value);
    if (save) { save.hidden = +wipe.value === orig; out.textContent = wipe.value + '%'; }
  });
  $('#progress-reset')?.addEventListener('click', () => { wipe.value = orig; setHouse(h, orig); save.hidden = true; });
}

/* ---------- client hero: before / after ---------- */
const hero = $('.hero[data-before]');
if (hero) {
  const range = $('[data-wipe="hero"]', hero);
  const draw = () => {
    const a = hero.clientWidth / hero.clientHeight, c = cutAt(+range.value, 0, 100, a);
    $('.im.d', hero).style.clipPath = c.cp;
    const l = $('.hl', hero); l.setAttribute('x1', c.x + c.s + '%'); l.setAttribute('x2', c.x - c.s + '%');
  };
  range.addEventListener('input', draw); addEventListener('resize', draw); draw();
}

/* ---------- room tour ---------- */
const rp = $('#rp');
if (rp) {
  const tour = JSON.parse($('#tour-data').textContent), strip = $('.slides', rp), turn = $('.turn', rp);
  const at = () => Math.round(Math.abs(strip.scrollLeft) / strip.clientWidth);
  const count = () => { const n = strip.children.length, i = Math.min(at(), n - 1); turn.hidden = n < 2; $('b', turn).textContent = `${i + 1} / ${n}`; $('[data-turn="-1"]', turn).disabled = !i; $('[data-turn="1"]', turn).disabled = i === n - 1; };
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-room]'), step = e.target.closest('[data-turn]');
    if (b) {
      $$('[data-room]').forEach(x => x.setAttribute('aria-pressed', x === b));
      strip.innerHTML = tour[b.dataset.room].map((p, i) => `<button type="button" data-lb="${esc(p.url)}" aria-label="كبّر الصورة ${esc(p.caption)}"><img src="${esc(p.url)}" alt="${esc(p.caption || b.textContent)}"${i ? ' loading="lazy"' : ''}>${p.kind ? `<em>${esc(p.kind)}</em>` : ''}</button>`).join('');
      strip.scrollLeft = 0; $('.cap', rp).textContent = b.textContent; count();
    }
    if (step) {
      const next = strip.children[at() + +step.dataset.turn];
      if (next) strip.scrollTo({ left: next.offsetLeft, behavior: 'smooth' });
    }
  });
  strip.addEventListener('scroll', count, { passive: true });
  count();
}

/* ---------- lightbox ---------- */
const lb = $('#lb');
document.addEventListener('click', e => {
  const b = e.target.closest('[data-lb]');
  if (!b || !lb) return;
  $('.pic', lb).style.backgroundImage = `url("${b.dataset.lb}")`;
  lb.showModal();
});

/* ---------- money inputs: 1500000 → 1,500,000 as you type ---------- */
document.addEventListener('input', e => {
  const el = e.target;
  if (!el.classList || !el.classList.contains('money')) return;
  const raw = el.value.replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[^\d.]/g, '');
  const [i, d] = raw.split('.');
  el.value = i ? (+i).toLocaleString('en-US') + (d !== undefined ? '.' + d.slice(0, 2) : '') : '';
});

/* ---------- record payment / expense dialog ---------- */
const dlg = $('#txn');
if (dlg) {
  const data = JSON.parse($('#txn-data').textContent);
  const forms = { in: $('#txn-in', dlg), out: $('#txn-out', dlg) };
  let mode = 'out';
  const cur = () => forms[mode];
  const after = () => {
    const f = cur(), pid = $('[name$="project"]', f).value, p = data[pid];
    const v = toNum($('.money', f).value);
    const box = $('.aft', f);
    if (!p) { box.hidden = true; return; }
    box.hidden = false;
    const b = p.net + (mode === 'in' ? 1 : -1) * v;
    const o = $('.aft .f', f); o.innerHTML = `<bdi dir="ltr">${S(b)}</bdi>`; o.classList.toggle('late', b < 0);
    $('.client-name', f) && ($('.client-name', f).textContent = p.client ? 'العميل: ' + p.client : '');
  };
  const fillStages = () => {
    const f = forms.out, sel = $('[name="exp-stage"]', f), pid = $('[name="exp-project"]', f).value;
    const keep = sel.value;
    sel.innerHTML = '<option value="">بدون مرحلة</option>' + (data[pid]?.stages || []).map(([id, n]) => `<option value="${id}">${esc(n)}</option>`).join('');
    if ([...sel.options].some(o => o.value === keep)) sel.value = keep;
  };
  const setMode = m => {
    mode = m;
    forms.in.hidden = m !== 'in'; forms.out.hidden = m !== 'out';
    $$('[data-mode]', dlg).forEach(b => b.setAttribute('aria-pressed', b.dataset.mode === m));
    $('#txn-title').textContent = m === 'in' ? 'سجّل دفعة' : 'سجّل مصروفًا';
    after();
  };
  const open = (m, pid) => {
    Object.values(forms).forEach(f => { f.reset(); $('[name="next"]', f).value = location.pathname + location.search; });
    if (pid) Object.values(forms).forEach(f => { $('[name$="project"]', f).value = pid; });
    fillStages(); setMode(m); dlg.showModal();
    setTimeout(() => $('.money', cur()).focus(), 30);
  };
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-add]');
    if (!b) return;
    e.preventDefault();
    open(b.dataset.add, b.dataset.p || $('[data-current-project]')?.dataset.currentProject || '');
  });
  $$('[data-mode]', dlg).forEach(b => b.addEventListener('click', () => {
    const pid = $('[name$="project"]', cur()).value;
    setMode(b.dataset.mode);
    if (pid) { $('[name$="project"]', cur()).value = pid; fillStages(); after(); }
  }));
  Object.values(forms).forEach(f => {
    f.addEventListener('input', after); f.addEventListener('change', after);
    f.addEventListener('submit', e => {
      if (!toNum($('.money', f).value)) { e.preventDefault(); $('.money', f).focus(); $('.money', f).classList.add('shake'); setTimeout(() => $('.money', f).classList.remove('shake'), 500); }
    });
  });
  $('[name="exp-project"]', forms.out).addEventListener('change', fillStages);
  $$('[data-close]', dlg).forEach(b => b.addEventListener('click', () => dlg.close()));
  if (location.hash === '#add-in' || location.hash === '#add-out') open(location.hash.slice(5), '');
}

/* ---------- suggested descriptions (البيان): tap to add, tap again to remove ---------- */
if ($('#txn-phrases')) {
  const phrases = JSON.parse($('#txn-phrases').textContent);
  $$('select[name$="-item"]').forEach(sel => {
    const input = $(`input[name="${sel.name.replace(/item$/, 'description')}"]`);
    if (!input) return;
    const box = document.createElement('div');
    box.className = 'chips'; box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'اقتراحات للبيان');
    const field = input.closest('.field');
    field ? field.append(box) : input.closest('label').after(box);
    const parts = () => input.value.split('+').map(s => s.trim()).filter(Boolean);
    const mark = () => { const on = parts(); $$('button', box).forEach(b => b.setAttribute('aria-pressed', on.includes(b.textContent))); };
    const fill = () => {
      box.innerHTML = [...(phrases[sel.value] || []), ...(phrases.all || [])].map(t => `<button type="button">${esc(t)}</button>`).join('');
      mark();
    };
    box.addEventListener('click', e => {
      const b = e.target.closest('button');
      if (!b) return;
      const on = parts(), t = b.textContent;
      const next = (on.includes(t) ? on.filter(x => x !== t) : [...on, t]).join(' + ');
      if (next.length <= (input.maxLength > 0 ? input.maxLength : 200)) input.value = next;
      mark();
    });
    sel.addEventListener('change', fill); input.addEventListener('input', mark);
    sel.form.addEventListener('reset', () => setTimeout(fill));
    fill();
  });
}

/* ---------- project form: percentage or fixed fee ---------- */
const feeRadios = $$('input[name="fee_type"]');
if (feeRadios.length) {
  const sync = () => { const v = $('input[name="fee_type"]:checked')?.value; $$('[data-fee]').forEach(el => el.hidden = el.dataset.fee !== v); };
  feeRadios.forEach(r => r.addEventListener('change', sync)); sync();
}

/* ---------- new project: the payment schedule is worked out from the contract value ---------- */
const scheduleBox = $('#schedule-box');
if (scheduleBox) {
  const value = $('#id_contract_value'), sync = () => { scheduleBox.hidden = !toNum(value.value); };
  value.addEventListener('input', sync); addEventListener('pageshow', sync); sync();
}

/* ---------- show / hide password ---------- */
document.addEventListener('click', e => {
  const b = e.target.closest('[data-pw]');
  if (!b) return;
  const i = b.parentElement.querySelector('input'); const show = i.type === 'password';
  i.type = show ? 'text' : 'password'; b.textContent = show ? 'إخفاء' : 'إظهار';
  b.setAttribute('aria-label', show ? 'إخفاء كلمة المرور' : 'إظهار كلمة المرور');
});

/* ---------- busy state on submit ---------- */
document.addEventListener('submit', e => {
  const f = e.target;
  if (e.defaultPrevented) return;
  const b = f.querySelector('[data-busy]');
  if (b) { b.classList.add('is-busy'); b.dataset.label = b.innerHTML; b.innerHTML = `<span class="spin" aria-hidden="true"></span> ${esc(b.dataset.busy)}`; }
});
addEventListener('pageshow', () => $$('[data-busy].is-busy').forEach(b => { b.classList.remove('is-busy'); if (b.dataset.label) b.innerHTML = b.dataset.label; }));

/* ---------- confirm destructive actions ---------- */
document.addEventListener('submit', e => {
  const msg = e.target.dataset.confirm;
  if (msg && !confirm(msg)) e.preventDefault();
}, true);

/* ---------- project form: client account section ---------- */
const modeRadios = $$('input[name="client_mode"]');
if (modeRadios.length) {
  const sync = () => {
    const m = $('input[name="client_mode"]:checked')?.value || 'new';
    $$('[data-client-mode]').forEach(el => el.hidden = el.dataset.clientMode !== m);
  };
  modeRadios.forEach(r => r.addEventListener('change', sync)); sync();
  const name = $('#id_client_full_name'), user = $('#id_client_username');
  let touched = !!user.value, t;
  user.addEventListener('input', () => { touched = !!user.value; });
  name.addEventListener('input', () => {
    if (touched) return;
    clearTimeout(t);
    t = setTimeout(async () => {
      if (!name.value.trim()) { user.value = ''; return; }
      try {
        const r = await fetch(user.dataset.suggestUrl + '?name=' + encodeURIComponent(name.value), { headers: { 'X-Requested-With': 'fetch' } });
        if (r.ok) { const j = await r.json(); if (!touched) user.value = j.username; }
      } catch (_) { /* the server suggests one on save anyway */ }
    }, 250);
  });
}

/* ---------- file inputs: preview and file name ---------- */
document.addEventListener('change', e => {
  const i = e.target;
  if (i.type !== 'file') return;
  const drop = i.closest('.drop');
  const name = drop && $('.fname', drop);
  if (name) name.textContent = i.files.length > 1 ? `${i.files.length} ملفات مختارة` : (i.files[0]?.name || name.dataset.empty || '');
  const pv = i.dataset.preview && document.getElementById(i.dataset.preview);
  if (pv && i.files[0] && i.files[0].type.startsWith('image/')) {
    const url = URL.createObjectURL(i.files[0]);
    pv.style.backgroundImage = `url("${url}")`; pv.textContent = '';
  }
});

/* ---------- receipt photos: made smaller on the phone before upload ---------- */
async function shrink(file) {
  if (!file.type.startsWith('image/')) return file;
  const url = URL.createObjectURL(file);
  try {
    const img = new Image(); img.src = url; await img.decode();
    const k = Math.min(1, 1800 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement('canvas');
    c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
    const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
    const blob = await new Promise(done => c.toBlob(done, 'image/jpeg', .8));
    if (!blob || (k === 1 && blob.size >= file.size)) return file;
    return new File([blob], file.name.replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' });
  } catch (_) { return file; /* the server checks it anyway */ } finally { URL.revokeObjectURL(url); }
}
/* several photos for a room or a project */
document.addEventListener('change', e => {
  const i = e.target;
  if (!i.matches?.('input[type=file][data-shrink]') || !i.files.length) return;
  const f = i.form, label = $('.fname', i.closest('label')), chosen = [...i.files], first = chosen[0];
  const work = (async () => {
    const d = new DataTransfer();
    for (const [n, file] of chosen.entries()) { label.textContent = `جارٍ التجهيز ${n + 1} من ${chosen.length}…`; d.items.add(await shrink(file)); } // one at a time: phones run out of memory
    if (i.files[0] !== first) return; // chose again meanwhile
    i.files = d.files;
    const mb = [...d.files].reduce((s, x) => s + x.size, 0) / 1048576;
    label.textContent = `${chosen.length > 1 ? chosen.length + ' صور جاهزة' : 'الصورة جاهزة'} (${mb.toFixed(1)} م.ب)`;
  })();
  const all = Promise.all([shrinking.get(f), work]).then(() => { if (shrinking.get(f) === all) shrinking.delete(f); });
  shrinking.set(f, all);
});
/* ---------- read a receipt photo in the browser (Tesseract, self-hosted) and fill the card ---------- */
/* Evens out shadows: every pixel is compared with the brightness around it. */
async function evenLight(file) {
  const img = new Image(), url = URL.createObjectURL(file); img.src = url; await img.decode(); URL.revokeObjectURL(url);
  const w = img.naturalWidth, h = img.naturalHeight;
  const draw = (cw, ch, src) => { const c = document.createElement('canvas'); c.width = cw; c.height = ch; const g = c.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(src, 0, 0, cw, ch); return [c, g]; };
  const [page, g] = draw(w, h, img), [small] = draw(Math.ceil(w / 32), Math.ceil(h / 32), img), [, around] = draw(w, h, small);
  const p = g.getImageData(0, 0, w, h), d = p.data, q = around.getImageData(0, 0, w, h).data;
  for (let i = 0; i < d.length; i += 4) {
    const v = (d[i] * .3 + d[i + 1] * .59 + d[i + 2] * .11) / Math.max(1, q[i] * .3 + q[i + 1] * .59 + q[i + 2] * .11);
    d[i] = d[i + 1] = d[i + 2] = Math.max(0, Math.min(1, (v - .45) / .45)) * 255;
  }
  g.putImageData(p, 0, 0);
  return page;
}
let reader; // loaded once, on the first photo
const loadReader = form => reader ||= (async () => {
  const full = u => new URL(u, location.href).href, o = form.dataset;
  if (!window.Tesseract) await new Promise((ok, no) => { const s = document.createElement('script'); s.src = o.lib; s.onload = ok; s.onerror = no; document.head.append(s); });
  return Tesseract.createWorker('ara', 1, { workerPath: full(o.worker), corePath: full(o.core), langPath: full(o.lang) });
})().catch(e => { reader = null; throw e; });
let readTurn = 0;
async function readReceipt(form, file) {
  const turn = ++readTurn, status = $('#read-status'), say = t => { if (turn === readTurn) status.textContent = t; };
  const byHand = 'اكتب البيانات بإيدك، والصورة هتتسجل مع المصروف.';
  if (!file.type.startsWith('image/')) return say('ملف PDF مش بيتقرا. ' + byHand);
  try {
    say('بقرا الإيصال… أول مرة بتاخد وقت أطول.');
    const worker = await loadReader(form), body = new URLSearchParams();
    for (const image of [await evenLight(file), file]) body.append('text', (await worker.recognize(image, { rotateAuto: true })).data.text);
    const r = await fetch(form.dataset.read, { method: 'POST', body, headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]', form).value } });
    if (!r.ok) throw r.status;
    const { values, notes } = await r.json();
    if (turn !== readTurn) return;
    let filled = 0;
    $$('[data-cell]', form).forEach(cell => {
      const name = cell.dataset.cell, input = $('select, input', cell);
      if (!(name in values) && name !== 'project') return;
      if (input.value && input.value !== input.dataset.read) return; // the engineer wrote it
      if (name in values) {
        input.value = input.dataset.read = values[name];
        if (input.value) filled++;
        input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
      }
      $('.note', cell)?.remove(); cell.classList.toggle('miss', !!notes[name]);
      if (notes[name]) { const n = document.createElement('span'); n.className = 'note'; n.textContent = notes[name]; cell.append(n); }
    });
    $('[name="text"]', form).value = ('من صورة الإيصال:\n' + body.get('text')).slice(0, 2000);
    say(filled > 1 ? 'اتملى اللي اتقرا. راجع المبلغ والتاريخ على الصورة، وكمّل البرتقالي.' : 'ماقدرتش أقرا بيانات كفاية. ' + byHand);
  } catch (_) { say('ماقدرتش أقرا الصورة. ' + byHand); }
}
const shrinking = new WeakMap(); // form → promise
document.addEventListener('change', e => {
  const i = e.target;
  if (!i.matches?.('input[type=file][name$="receipt"]') || !i.files.length) return;
  const f = i.form, label = $('.fname', i.closest('label')), chosen = i.files[0];
  label.textContent = 'جارٍ التجهيز…';
  const work = shrink(chosen).then(small => {
    if (i.files[0] !== chosen) return;
    if (small !== chosen) { const d = new DataTransfer(); d.items.add(small); i.files = d.files; }
    label.textContent = `تم اختيار الإيصال (${Math.max(1, Math.round(small.size / 1024))} ك.ب)`;
    if (f.dataset.read) readReceipt(f, small);
  });
  const all = Promise.all([shrinking.get(f), work]).then(() => {
    if (shrinking.get(f) === all) shrinking.delete(f);
    if (f.matches('[data-auto]')) { label.textContent = 'جارٍ الرفع…'; f.submit(); }
  });
  shrinking.set(f, all);
});

/* ---------- warn about an expense that may already be recorded (same project, amount and date) ---------- */
const guards = $$('[data-similar]').map(el => {
  const scope = el.closest('[data-draft]') || el.closest('form');
  const val = n => $(`[name$="-${n}"]`, scope)?.value || '';
  const key = () => {
    if ($('.skip input', scope)?.checked || ($('[name$="-kind"]', scope) && val('kind') !== 'expense')) return '';
    const p = val('project'), a = toNum(val('amount')), d = val('date');
    return p && a && d ? new URLSearchParams({ project: p, amount: a, date: d, exclude: el.dataset.exclude || '' }).toString() : '';
  };
  const ok = $('input', el), box = $('div', el);
  const g = { el, form: el.closest('form'), last: key(), seen: 'told' in el.dataset, pending: null, found: () => !!box.firstElementChild };
  g.check = () => {
    const k = key();
    if (k === g.last) return g.pending;
    g.last = k; g.seen = false; box.innerHTML = ''; ok.value = '';
    if (!k) return g.pending = null;
    const mine = fetch('/transactions/similar/?' + k, { headers: { 'X-Requested-With': 'fetch' } })
      .then(r => r.ok && !r.redirected ? r.text() : '').catch(() => '')
      .then(html => {
        if (g.last !== k) return;
        box.innerHTML = html.trim(); ok.value = $$('a', box).map(a => a.pathname.match(/(\d+)\/$/)[1]).join(',');
      }).finally(() => { if (g.pending === mine) g.pending = null; });
    return g.pending = mine;
  };
  scope.addEventListener('change', g.check);
  return g;
});

/* Before sending: finish the photo, and stop once on a missing field or a possible repeat. Staying on the page keeps the chosen photos. */
document.addEventListener('submit', async e => {
  const f = e.target, by = e.submitter, mine = guards.filter(g => g.form === f);
  const stop = () => { e.preventDefault(); e.stopImmediatePropagation(); };
  const empty = f.id === 'drafts' && $$('[data-draft]:not(.off) [data-cell].miss:not([hidden])', f).find(c => !$('select, input', c).value);
  if (empty) { stop(); empty.scrollIntoView({ block: 'center' }); $('select, input', empty).focus({ preventScroll: true }); return; }
  mine.forEach(g => g.check());
  const warn = () => {
    const open = mine.filter(g => g.found() && !g.seen);
    open.forEach(g => { g.seen = true; });
    open[0]?.el.scrollIntoView({ block: 'center' });
    return open.length > 0;
  };
  if (shrinking.has(f) || mine.some(g => g.pending)) {
    stop();
    await shrinking.get(f); await Promise.all(mine.map(g => g.pending));
    if (!warn()) f.requestSubmit(by);
  } else if (warn()) stop();
}, true);

/* ---------- place a room label on the apartment model ---------- */
document.addEventListener('click', e => {
  const m = e.target.closest('[data-place]');
  if (!m) return;
  const r = m.getBoundingClientRect();
  const x = ((e.clientX - r.left) / r.width * 100).toFixed(1), y = ((e.clientY - r.top) / r.height * 100).toFixed(1);
  const f = document.getElementById(m.dataset.place);
  f.querySelector('[name="x"]').value = x; f.querySelector('[name="y"]').value = y;
  const dot = m.querySelector('.hot'); dot.hidden = false; dot.style.left = x + '%'; dot.style.top = y + '%';
});
document.addEventListener('click', e => {
  const b = e.target.closest('[data-clear-spot]');
  if (!b) return;
  const f = document.getElementById(b.dataset.clearSpot);
  f.querySelector('[name="x"]').value = ''; f.querySelector('[name="y"]').value = '';
  const dot = f.querySelector('.hot'); if (dot) dot.hidden = true;
});

/* ---------- user menu ---------- */
const um = $('.um');
if (um) {
  const btn = $('button', um), menu = $('.menu', um);
  btn.addEventListener('click', () => { const open = menu.hidden; menu.hidden = !open; btn.setAttribute('aria-expanded', open); });
  document.addEventListener('click', e => { if (!um.contains(e.target)) { menu.hidden = true; btn.setAttribute('aria-expanded', false); } });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { menu.hidden = true; btn.setAttribute('aria-expanded', false); } });
}

/* ---------- toasts ---------- */
$$('.toast').forEach((t, i) => {
  $('button', t)?.addEventListener('click', () => t.remove());
  if (!t.classList.contains('error')) setTimeout(() => { t.style.transition = 'opacity .4s'; t.style.opacity = 0; setTimeout(() => t.remove(), 400); }, 5200 + i * 600);
});

/* ---------- clickable table rows ---------- */
document.addEventListener('click', e => {
  const tr = e.target.closest('tr[data-href]');
  if (tr && !e.target.closest('a,button,input,form')) location.href = tr.dataset.href;
});

/* ---------- copy credentials ---------- */
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-copy]');
  if (!b) return;
  try { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = 'تم النسخ'; setTimeout(() => b.textContent = 'نسخ بيانات الدخول', 2000); } catch (_) { /* clipboard blocked: the text stays visible */ }
});

/* ---------- quick entry: draft cards ---------- */
const drafts = $('#drafts');
if (drafts) {
  const cell = (card, name) => $(`[data-cell="${name}"]`, card);
  const input = (card, name) => $('select, input', cell(card, name));
  const settle = c => { if ($('select, input', c).value) { c.classList.remove('miss'); $('.note', c)?.remove(); } };
  const sync = () => {
    let missing = false;
    $$('[data-draft]', drafts).forEach(card => {
      const kind = input(card, 'kind').value, off = $('.skip input', card).checked;
      cell(card, 'item').hidden = cell(card, 'category').hidden = kind === 'payment';
      const chips = $('.chips', card); if (chips) chips.hidden = kind === 'payment';
      cell(card, 'payment_type').hidden = kind === 'expense';
      card.classList.toggle('off', off);
      if (!off && (!input(card, 'date').value || !input(card, 'method').value)) missing = true;
    });
    $('.fill', drafts).hidden = !missing;
  };
  drafts.addEventListener('change', e => { const c = e.target.closest('[data-cell]'); if (c) settle(c); sync(); });
  drafts.addEventListener('input', e => { const c = e.target.closest('[data-cell]'); if (c) settle(c); });
  drafts.addEventListener('click', e => {
    const pick = e.target.closest('[data-pick]'), fill = e.target.closest('[data-fill]');
    if (pick) { const c = pick.closest('[data-cell]'); $('select', c).value = pick.dataset.pick; settle(c); }
    if (fill) $$('[data-draft]', drafts).forEach(card => {
      const i = input(card, fill.dataset.fill);
      if (!i.value) { i.value = fill.dataset.value; settle(cell(card, fill.dataset.fill)); }
    });
    sync();
  });
  /* the server also refuses a second save of the same drafts */
  let sent = false;
  drafts.addEventListener('submit', e => { if (sent) e.preventDefault(); sent = true; });
  addEventListener('pageshow', () => { sent = false; sync(); });
  sync();
}
}
