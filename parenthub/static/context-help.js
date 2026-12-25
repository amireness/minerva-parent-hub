const tour = document.getElementById('family-tour');
const trigger = document.querySelector('[data-tour-start]');

if (tour && trigger && typeof tour.showPopover === 'function') {
  const steps = [
    { url: '/', selector: '[data-tour-home="admissions"]', title: 'Explore Admissions', copy: 'Open the highlighted Admissions card.' },
    { url: '/guide', selector: '[data-tour-questions] a', title: 'Choose an admissions question', copy: 'Open the first question to see how applying works.' },
    { url: '/guide?topic=understand', selector: '[data-tour-nav="aid"]', title: 'Open Financial Aid', copy: 'Use the highlighted navigation link to switch guides.' },
    { url: '/financial-aid', selector: 'a[href="/financial-aid?view=cost"]', title: 'Find the cost example', copy: 'Open Where does the money go?' },
    { url: '/financial-aid?view=cost', selector: '[data-tour-cost]', title: 'Explore student expenses', copy: 'Select $5,600 on the chart or use the highlighted button.' },
    { url: '/financial-aid?view=cost', selector: '#cost-student', title: 'See what the student pays', copy: 'The highlighted explanation shows why this amount is separate from the Minerva bill.' },
  ];
  const key = 'family-hub-tour';
  const heading = tour.querySelector('h2');
  const back = tour.querySelector('[data-tour-back]');
  const finish = tour.querySelector('[data-tour-next]');
  const continuation = tour.querySelector('[data-tour-link]');
  let current;
  let target;
  let frame;

  function position() {
    const rect = target.getBoundingClientRect();
    const margin = 12;
    const gap = 14;
    const { offsetWidth: width, offsetHeight: height } = tour;
    const left = Math.max(margin, Math.min(rect.left, innerWidth - width - margin));
    const below = rect.bottom + gap + height <= innerHeight - margin || rect.top - gap - height < margin;
    const top = below ? rect.bottom + gap : rect.top - gap - height;
    tour.style.left = `${left}px`;
    tour.style.top = `${Math.max(margin, Math.min(top, innerHeight - height - margin))}px`;
    tour.style.setProperty('--tour-arrow', `${Math.max(16, Math.min(rect.left + rect.width / 2 - left, width - 16))}px`);
    tour.dataset.side = below ? 'below' : 'above';
  }

  function go(index) {
    sessionStorage.setItem(key, String(index));
    const destination = new URL(steps[index].url, location.origin);
    if (destination.pathname !== location.pathname || destination.search !== location.search) {
      location.assign(destination);
      return;
    }
    show(index);
  }

  function show(index) {
    target?.classList.remove('tour-target');
    current = index;
    const step = steps[index];
    target = document.querySelector(step.selector);
    if (index === steps.length - 1 && target?.hidden) document.querySelector('[data-tour-cost]')?.click();
    const missing = !target;
    if (missing) target = trigger;
    target.classList.add('tour-target');
    heading.textContent = step.title;
    tour.querySelector('[data-tour-copy]').textContent = step.copy;
    back.disabled = index === 0;
    finish.hidden = index !== steps.length - 1;
    continuation.hidden = !missing || !steps[index + 1];
    if (!continuation.hidden) continuation.href = steps[index + 1].url;
    target.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    if (!tour.matches(':popover-open')) tour.showPopover();
    heading.focus({ preventScroll: true });
    position();
  }

  function exit() {
    sessionStorage.removeItem(key);
    target?.classList.remove('tour-target');
    target = null;
    tour.hidePopover();
    trigger.focus();
  }

  trigger.hidden = false;
  trigger.addEventListener('click', () => go(0));
  tour.querySelector('[data-tour-restart]').addEventListener('click', () => go(0));
  back.addEventListener('click', () => go(current - 1));
  finish.addEventListener('click', exit);
  tour.querySelector('[data-tour-skip]').addEventListener('click', exit);
  continuation.addEventListener('click', event => {
    event.preventDefault();
    go(current + 1);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && target) exit();
    if (event.key === 'Tab' && document.activeElement === heading && event.shiftKey && target !== trigger) {
      event.preventDefault();
      target.focus();
    }
  });
  document.addEventListener('click', event => {
    if (!target || target === trigger || !target.contains(event.target) || current >= steps.length - 1) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.defaultPrevented) return;
    sessionStorage.setItem(key, String(current + 1));
    if (target.tagName !== 'A') show(current + 1);
  });
  function queuePosition() {
    cancelAnimationFrame(frame);
    if (target) frame = requestAnimationFrame(() => { if (target) position(); });
  }
  window.addEventListener('resize', queuePosition);
  window.addEventListener('scroll', queuePosition, true);
  function resume() {
    const saved = sessionStorage.getItem(key);
    const index = Number(saved);
    if (saved === null || !steps[index]) return;
    const expected = new URL(steps[index].url, location.origin);
    if (expected.pathname === location.pathname && expected.search === location.search) show(index);
    else if (target) {
      target.classList.remove('tour-target');
      target = null;
      tour.hidePopover();
    }
  }
  resume();
  window.addEventListener('pageshow', event => { if (event.persisted) resume(); });
}
