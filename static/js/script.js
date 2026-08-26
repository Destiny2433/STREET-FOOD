document.addEventListener('DOMContentLoaded', () => {
  const popup = document.getElementById('welcomePopup');
  if (popup) {
    const closePopup = () => popup.classList.add('hidden');
    document.getElementById('closePopup').addEventListener('click', closePopup);
    document.getElementById('popupOrder').addEventListener('click', closePopup);
  }

  const toggle = document.querySelector('.menu-toggle');
  const links = document.querySelector('.nav-links');
  if (toggle && links) {
    toggle.addEventListener('click', () => {
      const isOpen = links.classList.toggle('open');
      toggle.setAttribute('aria-expanded', String(isOpen));
    });
    links.querySelectorAll('a').forEach((link) => {
      link.addEventListener('click', () => links.classList.remove('open'));
    });
  }

  if (window.gsap && !document.body.classList.contains('admin-body') && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    if (window.ScrollTrigger) gsap.registerPlugin(ScrollTrigger);
    if (document.querySelector('.hero-content')) {
      gsap.from('.hero-content > *', { opacity: 0, y: 25, duration: 0.7, stagger: 0.12, delay: 0.15 });
    }
    gsap.from('.ad-card, .catering-form', { opacity: 0, y: 24, scale: 0.98, duration: 0.55, stagger: 0.1, delay: 0.1, scrollTrigger: { trigger: '.ads-section, .catering-section', start: 'top 85%' } });
    if (window.ScrollTrigger && document.querySelector('.menu-grid')) {
      gsap.from('.menu-card', { scrollTrigger: { trigger: '.menu-grid', start: 'top 82%' }, opacity: 0, y: 35, scale: 0.96, duration: 0.55, stagger: 0.1 });
    }
    gsap.utils.toArray('.about-section, .order-section, footer').forEach((section) => {
      gsap.from(section.querySelectorAll('.container > *'), { scrollTrigger: { trigger: section, start: 'top 82%' }, opacity: 0, y: 28, duration: 0.65, stagger: 0.12 });
    });
  }
});
