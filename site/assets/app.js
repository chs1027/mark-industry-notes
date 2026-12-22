const tiles = [...document.querySelectorAll('.tile')];
const panelOf = t => document.getElementById(t.getAttribute('aria-controls'));

function open(tile) {
  const same = !tile || tile.getAttribute('aria-expanded') === 'true';
  tiles.forEach(t => { t.setAttribute('aria-expanded', 'false'); panelOf(t).classList.remove('open'); });
  if (same) return history.replaceState(null, '', location.pathname);
  tile.setAttribute('aria-expanded', 'true');
  const panel = panelOf(tile);
  panel.classList.add('open');
  history.replaceState(null, '', '#' + encodeURIComponent(panel.querySelector('h3').textContent));
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  panel.scrollIntoView({ block: 'nearest', behavior: calm ? 'auto' : 'smooth' });
}
tiles.forEach(t => t.addEventListener('click', () => open(t)));

let wanted = '';
try { wanted = decodeURIComponent(location.hash.slice(1)); } catch {}
if (wanted) {
  const hit = tiles.find(t => panelOf(t).querySelector('h3').textContent === wanted);
  if (hit) open(hit);
}

const hist = document.querySelector('.hist');
if ('IntersectionObserver' in window) {
  new IntersectionObserver((list, io) => list.forEach(e => {
    if (e.isIntersecting) { hist.classList.add('seen'); io.disconnect(); }
  }), { threshold: .25 }).observe(hist);
} else hist.classList.add('seen');
