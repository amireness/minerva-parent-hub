const search = document.querySelector('#term-search');
if (search) {
  document.querySelector('#term-search-controls').hidden = false;
  const terms = [...document.querySelectorAll('.aid-term')];
  search.addEventListener('input', () => {
    const words = search.value.toLowerCase().trim().split(/\s+/);
    for (const term of terms) {
      const text = `${term.textContent} ${term.dataset.aliases}`.toLowerCase();
      term.hidden = !words.every(word => text.includes(word));
    }
    const visible = terms.filter(term => !term.hidden).length;
    document.querySelector('#term-search-result').textContent =
      visible ? `${visible} ${visible === 1 ? 'term' : 'terms'} found` : 'No matching terms. Try another word.';
  });
}

const resourceLibrary = document.querySelector('.financial-resource-center');
const quickView = resourceLibrary?.querySelector('.resource-quick-view');
if (typeof quickView?.showModal === 'function') {
  const main = quickView.closest('main');
  const title = quickView.querySelector('#resource-quick-view-title');
  const content = quickView.querySelector('.quick-view-content');
  const close = quickView.querySelector('.quick-view-close');
  let opener;
  let scrollTop;
  let backdropPress = false;

  for (const card of resourceLibrary.querySelectorAll('a[data-resource]')) {
    card.setAttribute('aria-haspopup', 'dialog');
  }
  resourceLibrary.addEventListener('click', event => {
    const card = event.target.closest('a[data-resource]');
    if (!card || event.defaultPrevented || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const preview = document.getElementById('resource-content-' + card.dataset.resource);
    if (!preview) return;
    event.preventDefault();
    if (quickView.open) return;
    opener = card;
    scrollTop = main.scrollTop;
    title.textContent = preview.dataset.title;
    content.replaceChildren(preview.content.cloneNode(true));
    quickView.showModal();
    quickView.scrollTop = 0;
    close.focus({ preventScroll: true });
  });

  function onBackdrop(event) {
    if (event.target !== quickView) return false;
    const bounds = quickView.getBoundingClientRect();
    return event.clientX < bounds.left || event.clientX >= bounds.right ||
           event.clientY < bounds.top || event.clientY >= bounds.bottom;
  }
  quickView.addEventListener('pointerdown', event => { backdropPress = onBackdrop(event); });
  quickView.addEventListener('click', event => {
    if (backdropPress && onBackdrop(event)) quickView.close();
    backdropPress = false;
  });
  close.addEventListener('click', () => quickView.close());
  quickView.addEventListener('close', () => {
    if (quickView.open || !opener) return;
    opener.focus({ preventScroll: true });
    main.scrollTop = scrollTop;
    opener = undefined;
    backdropPress = false;
  });
  quickView.addEventListener('keydown', event => {
    if (event.key !== 'Tab') return;
    const links = content.querySelectorAll('a[href]');
    const last = links[links.length - 1] || close;
    if (event.shiftKey && document.activeElement === close) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      close.focus();
    }
  });
}

const converter = document.querySelector('#demo-converter');
if (converter) {
  converter.hidden = false;
  const factors = { USD: 1, EUR: 0.9, GBP: 0.8, CAD: 1.35 };
  const amount = document.querySelector('#demo-amount');
  const from = document.querySelector('#demo-from');
  const to = document.querySelector('#demo-to');
  const result = document.querySelector('#demo-result');
  function convert() {
    const value = amount.valueAsNumber;
    if (!Number.isFinite(value) || !amount.checkValidity()) {
      amount.setAttribute('aria-invalid', 'true');
      result.textContent = 'Enter an example amount between 0 and 1,000,000,000.';
      return;
    }
    amount.removeAttribute('aria-invalid');
    const rate = factors[to.value] / factors[from.value];
    const format = new Intl.NumberFormat('en-US', { maximumFractionDigits: 6 });
    const money = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    result.textContent = `${format.format(value)} ${from.value} ≈ ${money.format(value * rate)} ${to.value} at 1 ${from.value} = ${format.format(rate)} ${to.value} (example rate).`;
  }
  document.querySelector('#demo-convert').addEventListener('click', convert);
  converter.addEventListener('input', () => {
    amount.removeAttribute('aria-invalid');
    result.textContent = '';
  });
  convert();
}

const preview = document.querySelector('#student-visibility');
if (preview) {
  function reflectPreview() {
    const choices = [...preview.querySelectorAll('input:checked')].map(input => input.value);
    preview.querySelector('output').textContent = choices.length
      ? `Example parent view: ${choices.join(', ')}.`
      : 'Example parent view: public guides only.';
  }
  preview.addEventListener('change', reflectPreview);
  reflectPreview();
}
if (document.querySelector('[data-aid-entry]') && location.hash) {
  const anchor = location.hash.slice(1);
  const legacy = { 'aid-checklist': 'tools', 'aid-tools': 'tools', 'document-examples': 'documents',
    'official-aid': 'process', glossary: 'glossary', translations: 'translations', currency: 'currency' };
  const view = anchor.startsWith('step-') ? 'step' : anchor.startsWith('term-') ? 'glossary' : legacy[anchor];
  if (view) {
    const destination = new URL(location.href);
    destination.hash = '';
    destination.searchParams.set('view', view);
    if (anchor.startsWith('step-')) destination.searchParams.set('step', anchor.slice(5));
    if (anchor.startsWith('term-')) destination.searchParams.set('term', anchor.slice(5));
    location.replace(destination);
  }
}
