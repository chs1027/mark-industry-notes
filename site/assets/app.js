const items = document.querySelectorAll('.rv, .board a');
if ('IntersectionObserver' in window) {
  const io = new IntersectionObserver(list => list.forEach(e => {
    if (e.isIntersecting) { e.target.classList.add('in-view'); io.unobserve(e.target); }
  }), { rootMargin: '0px 0px -8% 0px' });
  items.forEach(el => io.observe(el));
} else items.forEach(el => el.classList.add('in-view'));

const prog = document.getElementById('prog');
let busy = false;
const paint = () => {
  const max = document.documentElement.scrollHeight - innerHeight;
  prog.style.transform = `scaleX(${max > 0 ? scrollY / max : 0})`;
  busy = false;
};
addEventListener('scroll', () => { if (!busy) { busy = true; requestAnimationFrame(paint); } }, { passive: true });

const buttons = document.querySelectorAll('[data-f]');
const filter = key => {
  buttons.forEach(b => b.setAttribute('aria-pressed', b.dataset.f === key));
  document.querySelectorAll('.card').forEach(c => { c.hidden = key !== 'all' && c.dataset.stage !== key; });
};
buttons.forEach(b => b.addEventListener('click', () => filter(b.dataset.f)));
document.querySelectorAll('.board a').forEach(a => a.addEventListener('click', () => {
  filter('all');
  const card = document.querySelector(a.getAttribute('href'));
  card.classList.add('in-view');
  card.querySelector('details').open = true;
}));
