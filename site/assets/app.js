const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

// 族群強弱：點一格展開原因
const tiles = $$('.tile');
const panelOf = t => document.getElementById(t.getAttribute('aria-controls'));
const nameOf = t => panelOf(t).querySelector('h3').textContent;
function toggle(tile) {
  const same = tile.getAttribute('aria-expanded') === 'true';
  tiles.forEach(t => { t.setAttribute('aria-expanded', 'false'); panelOf(t).classList.remove('open'); });
  if (same) return history.replaceState(null, '', location.pathname);
  tile.setAttribute('aria-expanded', 'true');
  panelOf(tile).classList.add('open');
  history.replaceState(null, '', '#' + encodeURIComponent(nameOf(tile)));
  panelOf(tile).scrollIntoView({ block: 'nearest', behavior: calm ? 'auto' : 'smooth' });
}
if (tiles.length) {
  tiles.forEach(t => t.addEventListener('click', () => toggle(t)));
  const fromHash = () => {
    let want = '';
    try { want = decodeURIComponent(location.hash.slice(1)); } catch {}
    const hit = want && tiles.find(t => nameOf(t) === want);
    if (hit && hit.getAttribute('aria-expanded') !== 'true') toggle(hit);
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
const say = n => n === 0 ? '今天' : n === 1 ? '明天' : `還有 ${n} 天`;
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
    const near = list.filter(x => x.n < 7), txt = x => `${say(x.n)}（${x.when}）${x.what}`;
    w.querySelector('span').textContent = near.length ? near.map(txt).join('；') : `沒有。下一個是 ${list[0].when} ${list[0].what}（${say(list[0].n)}）`;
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
