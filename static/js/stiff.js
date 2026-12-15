// Shared behaviour for the STIFF pages: nav highlighting, figure lightbox, back-to-top, disabled links.
(function () {
  // Disabled "coming soon" buttons should not jump to the top of the page.
  document.querySelectorAll('a[disabled]').forEach(a => a.addEventListener('click', e => e.preventDefault()));

  // --- Highlight the nav entry of the section currently on screen ---
  const navLinks = [...document.querySelectorAll('.nav a[href^="#"]')]
    .map(a => ({ a, target: document.getElementById(a.getAttribute('href').slice(1)) }))
    .filter(x => x.target);
  function updateNav() {
    let current = null;
    for (const x of navLinks) if (x.target.getBoundingClientRect().top <= 90) current = x;
    navLinks.forEach(x => x.a.classList.toggle('active', x === current));
    if (current && !current.a.dataset.seen) { /* keep the active entry visible in the scrollable mobile nav */
      navLinks.forEach(x => delete x.a.dataset.seen);
      current.a.dataset.seen = '1';
      const nav = current.a.closest('.nav');
      if (nav && nav.scrollWidth > nav.clientWidth) {
        nav.scrollTo({ left: current.a.offsetLeft - nav.clientWidth / 2 + current.a.offsetWidth / 2, behavior: 'smooth' });
      }
    }
  }

  // --- Back-to-top button ---
  const toTop = document.createElement('button');
  toTop.className = 'to-top';
  toTop.setAttribute('aria-label', 'Back to top');
  toTop.innerHTML = '&#8593;';
  toTop.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
  document.body.append(toTop);

  let ticking = false;
  window.addEventListener('scroll', () => {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(() => {
      if (navLinks.length) updateNav();
      toTop.classList.toggle('show', window.scrollY > 900);
      ticking = false;
    });
  }, { passive: true });
  if (navLinks.length) updateNav();

  // --- Lightbox: click any figure (also ones added later, e.g. the force grid) to enlarge it ---
  const box = document.createElement('div');
  box.className = 'lightbox';
  box.innerHTML = '<button class="close" aria-label="Close">&times;</button><img alt=""><p></p>';
  document.body.append(box);
  const boxImg = box.querySelector('img'), boxCap = box.querySelector('p');
  const close = () => box.classList.remove('open');
  box.addEventListener('click', close);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  document.addEventListener('click', e => {
    const img = e.target.closest('img.fig');
    if (!img || img.closest('a')) return;
    boxImg.src = img.currentSrc || img.src;
    boxImg.alt = img.alt;
    boxCap.textContent = img.alt;
    box.classList.add('open');
  });
})();
