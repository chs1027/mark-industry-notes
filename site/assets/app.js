const $$ = (s, el = document) => [...el.querySelectorAll(s)];

// 產業熱度：點一塊，說明卡放在那一排下面。再點一次收起來，一次只開一張
const heat = $$('.hb'), cardOf = t => document.getElementById(t.getAttribute('aria-controls'));
let on = null;
function place() {
  const row = $$(':scope > .hb', on.parentElement).filter(t => t.offsetTop === on.offsetTop);
  row[row.length - 1].after(cardOf(on));
}
function shut() {
  if (!on) return;
  on.setAttribute('aria-expanded', 'false'); cardOf(on).classList.remove('open'); on = null;
  history.replaceState(null, '', location.pathname);
}
function show(t) {
  shut(); on = t; place();
  t.setAttribute('aria-expanded', 'true'); cardOf(t).classList.add('open');
  history.replaceState(null, '', '#' + encodeURIComponent(t.id));
}
if (heat.length) {
  heat.forEach(t => {
    t.addEventListener('click', () => { if (on === t) return shut(); show(t); cardOf(t).scrollIntoView({ block: 'nearest' }); });
    cardOf(t).querySelector('button').addEventListener('click', () => { shut(); t.focus(); });
  });
  matchMedia('(min-width:1000px)').addEventListener('change', () => { if (!on) return; const c = cardOf(on); c.classList.remove('open'); place(); c.classList.add('open'); });
}
// 從別頁點過來：#t-名稱 打開熱度牆的那一塊，#族群名稱 打開「每週觀察」的那一塊
if (document.body.classList.contains('heat')) {
  const fromHash = () => {
    let want = '';
    try { want = decodeURIComponent(location.hash.slice(1)).replace(/\s/g, ''); } catch {}
    const hit = want && document.getElementById(want);
    if (!hit) return;
    if (hit.matches('.hb')) { if (on !== hit) show(hit); hit.scrollIntoView(); }
    if (hit.matches('.wk')) { hit.open = true; hit.scrollIntoView(); }
  };
  fromHash();
  addEventListener('hashchange', fromHash);
}

// 長條圖捲到才長出來
$$('[data-seen]').forEach(el => {
  if (!('IntersectionObserver' in window)) return el.classList.add('seen');
  new IntersectionObserver((list, io) => list.forEach(e => {
    if (e.isIntersecting) { el.classList.add('seen'); io.disconnect(); }
  }), { threshold: .2 }).observe(el);
});

// 目前位置在供應鏈選單上要看得到
$$('.chain [aria-current], .site nav [aria-current]').forEach(a => {
  const box = a.closest('ol, nav');
  box.scrollLeft = a.offsetLeft - box.clientWidth / 2 + a.offsetWidth / 2;
});

// 還有幾天（用台灣日期算）
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Taipei' }).format(new Date());
const until = d => Math.round((Date.parse(d) - Date.parse(today)) / 864e5);
const say = n => n === 0 ? '今天' : `還有 ${n} 天`;
const el = (tag, txt, cls) => { const e = document.createElement(tag); if (txt) e.textContent = txt; if (cls) e.className = cls; return e; };

const next = document.getElementById('next');
if (next) {
  let best = null;
  $$('.dates li').forEach(li => {
    const all = li.dataset.d ? li.dataset.d.split(',').map(until) : [];
    if (!all.length) return;
    const n = all.filter(x => x >= 0).sort((a, b) => a - b)[0];
    if (n === undefined) return li.classList.add('past');
    li.querySelector('.left').textContent = say(n);
    if (!best || n < best.n) best = { n, when: li.querySelector('strong').textContent, what: li.querySelector('p').textContent };
  });
  if (best) {
    const p = el('p', best.what);
    p.prepend(el('small', '下一個日子：' + best.when));
    next.append(el('b', say(best.n)), p);
    next.hidden = false;
  }
}
const soon = document.getElementById('soon');
if (soon) {
  const list = JSON.parse(soon.querySelector('script').textContent)
    .map(([d, when, what]) => ({ n: until(d), when, what })).filter(x => x.n >= 0).sort((a, b) => a.n - b.n).slice(0, 3);
  list.forEach(x => {
    const li = el('li');
    li.append(el('strong', x.when), el('p', x.what), el('span', say(x.n), 'left'));
    soon.querySelector('ul').append(li);
  });
  soon.hidden = !list.length;
  // 最上面的「7 天內的大事」也從同一份日子抓，兩邊不會不一樣
  const w = document.getElementById('week7');
  if (w && list.length) {
    const near = list.filter(x => x.n < 7), row = x => { const li = el('li'); li.append(el('strong', x.when), el('p', x.what), el('span', say(x.n), 'left')); return li; };
    w.querySelector('ul').append(...(near.length ? near : list.slice(0, 1)).map(row));
    if (!near.length) w.querySelector('b').textContent = '📅 7 天內沒有大事，下一個是';
    w.hidden = false;
  }
}

// 名詞小辭典：邊打邊找
const q = document.getElementById('q');
if (q) q.addEventListener('input', () => {
  const key = q.value.trim().toLowerCase();
  let hits = 0;
  $$('.terms').forEach(dl => {
    let any = false;
    $$(':scope > div', dl).forEach(d => {
      const ok = !key || d.textContent.toLowerCase().includes(key);
      d.hidden = !ok;
      if (ok) { any = true; hits++; }
    });
    dl.closest('section').hidden = !any;
  });
  document.querySelector('.chips').hidden = !!key;
  document.getElementById('qn').textContent = key ? (hits ? `找到 ${hits} 個` : '沒有這個詞') : '';
});

// 產業列表：找產業、公司或代號，也可以只看每週整理的
const fi = document.getElementById('fi');
if (fi) {
  const fw = document.getElementById('fw'), say = document.getElementById('fn');
  const run = () => {
    const key = fi.value.trim().toLowerCase(), week = fw.getAttribute('aria-pressed') === 'true';
    let hits = 0;
    $$('.grp').forEach(s => {
      let any = false;
      $$('li[data-k]', s).forEach(li => {
        const ok = (!key || li.dataset.k.includes(key)) && (!week || 'w' in li.dataset);
        li.hidden = !ok;
        if (ok) { any = true; hits++; }
      });
      s.hidden = !any;
    });
    $$('.chips a').forEach(a => { a.hidden = document.querySelector(a.getAttribute('href')).hidden; });
    say.textContent = key ? (hits ? `找到 ${hits} 個` : '沒有找到') : '';
  };
  fi.addEventListener('input', run);
  fw.addEventListener('click', () => { fw.setAttribute('aria-pressed', fw.getAttribute('aria-pressed') !== 'true'); run(); });
  run();
}
