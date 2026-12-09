// Optional local browser smoke check: Node 22+, Chrome, and the Python venv.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const out = path.join(root, 'build', 'qa', `flask-${Date.now()}`);
fs.mkdirSync(out, { recursive: true });
const python = process.env.PYTHON || path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const chromePath = process.env.CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const port = Number(process.env.FLASK_TEST_PORT || 5087);
const debugPort = Number(process.env.CHROME_TEST_PORT || 9387);
const origin = `http://127.0.0.1:${port}`;
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
for (const url of [origin, `http://127.0.0.1:${debugPort}/json/version`]) {
  let occupied = false;
  try { await fetch(url, { signal: AbortSignal.timeout(500) }); occupied = true; } catch {}
  assert.ok(!occupied, `Port already occupied: ${url}`);
}
const env = { ...process.env, SECRET_KEY: randomBytes(32).toString('hex'), DATABASE_URL: 'sqlite:///' + path.join(out, 'smoke.sqlite').replaceAll('\\', '/') };
const server = spawn(python, ['tests/browser_cabinet_server.py', String(port)], {
  cwd: root, env,
  stdio: 'ignore', windowsHide: true,
});
let chrome, socket;
try {
  let ready = false;
  for (let i = 0; i < 60; i++) {
    try { ready = (await fetch(origin + '/guide')).ok; } catch {}
    if (ready) break;
    await pause(200);
  }
  assert.ok(ready, 'Flask did not start');
  chrome = spawn(chromePath, ['--headless=new', '--no-first-run', '--no-default-browser-check',
    `--remote-debugging-port=${debugPort}`, `--user-data-dir=${path.join(out, 'browser-profile')}`, 'about:blank'],
    { stdio: 'ignore', windowsHide: true });
  let target;
  for (let i = 0; i < 60; i++) {
    try { target = (await fetch(`http://127.0.0.1:${debugPort}/json/list`).then(r => r.json())).find(t => t.type === 'page'); } catch {}
    if (target) break;
    await pause(200);
  }
  assert.ok(target, 'Chrome did not start');
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  let sequence = 0;
  const pending = new Map();
  socket.onmessage = event => {
    const message = JSON.parse(event.data);
    if (pending.has(message.id)) {
      const { resolve, reject, timer } = pending.get(message.id);
      clearTimeout(timer);
      pending.delete(message.id);
      if (message.error) reject(new Error(JSON.stringify(message.error)));
      else resolve(message.result);
    }
  };
  const cdp = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++sequence;
    const timer = setTimeout(() => reject(new Error(`Timeout: ${method}`)), 10000);
    pending.set(id, { resolve, reject, timer });
    socket.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async expression => {
    const result = await cdp('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    assert.ok(!result.exceptionDetails, JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const waitFor = async expression => {
    for (let i = 0; i < 80; i++) {
      if (await evaluate(expression)) return;
      await pause(50);
    }
    assert.fail(`Browser condition timed out: ${expression}`);
  };
  const navigate = async pathname => {
    await cdp('Page.navigate', { url: origin + pathname });
    await waitFor(`location.pathname + location.search === ${JSON.stringify(pathname)} && document.readyState === 'complete'`);
  };
  const submit = async (values, destination, selector = 'form[method="post"]:not(.inline-form)') => {
    const busy = await evaluate(`(() => { const form = document.querySelector(${JSON.stringify(selector)});
      for (const [name, value] of Object.entries(${JSON.stringify(values)})) {
        const field = form.elements.namedItem(name);
        field.value = value;
      } window.__formSubmitting = true; form.requestSubmit();
      return form.getAttribute('aria-busy') === 'true' && form.querySelector('button[type="submit"]').disabled; })()`);
    assert.ok(busy, 'Submission shows busy feedback and prevents repeat clicks');
    await waitFor(`!window.__formSubmitting && location.pathname === ${JSON.stringify(destination)} && document.readyState === 'complete'`);
  };
  await cdp('Page.enable');
  await cdp('Runtime.enable');
  await cdp('Emulation.setDeviceMetricsOverride', { width: 375, height: 900, deviceScaleFactor: 1, mobile: false });
  const responsive = async (page, name = page.slice(1).replaceAll('/', '-') || 'home') => {
    await navigate(page);
    assert.equal(await evaluate(`document.querySelectorAll('h1').length`), 1, `${page} needs one page heading`);
    for (const scheme of ['light', 'dark']) {
      await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }] });
      for (const width of [375, 640, 800, 1280, 1600, 900, 768, 480, 320, 375]) {
        await cdp('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
        const overflow = await evaluate(`({width:innerWidth, document:document.documentElement.scrollWidth, main:document.querySelector('main').scrollWidth, client:document.querySelector('main').clientWidth})`);
        assert.ok(overflow.document <= width && overflow.main <= overflow.client, `${page} ${scheme} ${width}: ${JSON.stringify(overflow)}`);
        assert.ok(await evaluate(`document.querySelector('.help-nav')?.textContent.trim() === 'Help'`), 'Help remains visible and labeled');
        if (page === '/') assert.equal(await evaluate(`document.querySelector('.landing-intro .button').getAttribute('href')`), '/guide');
        if (name === 'aid-step') {
          const active = width >= 850 ? '.workspace-sidebar' : '.workspace-mobile';
          assert.ok(await evaluate(`document.querySelector('${active}').getBoundingClientRect().width > 0`));
        }
        if (name === 'aid-step' && width === 375) {
          assert.ok(await evaluate(`new Set([...document.querySelectorAll('.primary-nav > a')].map(link => link.offsetTop)).size === 1`), 'Parent navigation stays on one row at 375px');
        }
        if (width === 375 || width === 1280 || ((name.startsWith('resource-center') || name === 'public-aid-translations') && [320, 768].includes(width))) {
          if (name.startsWith('resource-center-')) {
            await evaluate(`document.querySelector('#resource-results').scrollIntoView({behavior: 'instant'})`);
          }
          const png = await cdp('Page.captureScreenshot', { format: 'png' });
          fs.writeFileSync(path.join(out, `${name}-${scheme}-${width}.png`), Buffer.from(png.data, 'base64'));
        }
      }
    }
  };
  for (const page of ['/', '/auth/login', '/deadlines', '/resources', '/help']) await responsive(page);
  await navigate('/');
  const key = async (name, code, modifiers = 0) => {
    const keyCode = name;
    await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: name, code: keyCode, windowsVirtualKeyCode: code, modifiers,
      ...(name === 'Enter' ? { text: '\r', unmodifiedText: '\r' } : {}) });
    await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: name, code: keyCode, windowsVirtualKeyCode: code, modifiers });
  };
  await key('Tab', 9);
  assert.ok(await evaluate(`document.activeElement.classList.contains('skip-link')`), 'Skip link is first keyboard stop');
  await key('Enter', 13);
  assert.ok(await evaluate(`document.activeElement.id === 'main-content'`), 'Skip link reaches main');
  const admissionsTopics = ['understand', 'student', 'school', 'parent', 'documents', 'next'];
  for (const topic of admissionsTopics) {
    await responsive('/guide?topic=' + topic, 'admissions-' + topic);
  }
  for (const width of [375, 1280]) {
    await cdp('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
    await navigate('/guide');
    for (const [index, topic] of admissionsTopics.entries()) {
      await waitFor(`document.readyState === 'complete' && document.querySelector('#admissions-${topic}')`);
      assert.equal(await evaluate(`document.querySelectorAll('main h1').length`), 1);
      if (index < admissionsTopics.length - 1) {
        await evaluate(`document.querySelector('#admissions-${topic} .button').focus()`);
        await key('Enter', 13);
      }
    }
    await evaluate(`document.querySelector('#admissions-next .actions a').click()`);
    await waitFor(`document.querySelector('#admissions-documents')`);
  }
  const learningTopics = ['understand', 'process', 'role', 'forms', 'offer'];
  for (const topic of learningTopics) {
    await responsive('/financial-aid?view=learn&topic=' + topic, 'aid-learn-' + topic);
  }
  for (const width of [375, 1280]) {
    await cdp('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
    await navigate('/');
    await evaluate(`document.querySelector('.primary-nav a[href="/financial-aid"]').focus()`);
    await key('Enter', 13);
    await waitFor(`location.pathname === '/financial-aid' && !location.search && document.querySelector('#learn-understand')`);
    if (width === 375) {
      await evaluate(`document.querySelector('.workspace-mobile > summary').focus()`);
      await key('Enter', 13);
      await waitFor(`document.querySelector('.workspace-mobile').open`);
      await key('Enter', 13);
      await waitFor(`!document.querySelector('.workspace-mobile').open`);
      assert.ok(await evaluate(`document.querySelector('#learn-understand .button').getBoundingClientRect().bottom <= innerHeight`));
    }
    for (const topic of learningTopics) {
      await waitFor(`document.readyState === 'complete' && document.querySelector('#learn-${topic}')`);
      assert.equal(await evaluate(`document.querySelectorAll('main h1').length`), 1);
      assert.ok(await evaluate(`document.querySelector('[aria-current="step"][href$="topic=${topic}"]')`));
      if (topic === 'process') {
        assert.deepEqual(await evaluate(`Array.from(document.querySelectorAll('#learn-process li h2'), h => h.textContent.trim())`),
          ['1. Apply', '2. Review', '3. Assess', '4. Receive a decision']);
        assert.equal(await evaluate(`getComputedStyle(document.querySelector('#learn-process li')).listStyleType`), 'none');
      }
      if (topic === 'forms') {
        assert.ok(await evaluate(`document.querySelector('.aid-resource[target="_blank"][rel="noopener noreferrer"]').href === 'https://www.minerva.edu/undergraduate/financial-aid/'`));
      }
      await evaluate(`document.querySelector('#learn-${topic} .button').click()`);
    }
    await waitFor(`document.querySelector('.financial-resource-center')`);
    const topicNavigator = width === 375 ? '.workspace-mobile' : '.workspace-sidebar';
    if (width === 375) {
      await evaluate(`document.querySelector('.workspace-mobile > summary').focus()`);
      await key('Enter', 13);
      await waitFor(`document.querySelector('.workspace-mobile').open`);
    }
    assert.ok(await evaluate(`document.querySelector('${topicNavigator} [aria-current="step"][href$="view=tools"]').getClientRects().length`));
    await evaluate(`document.querySelector('${topicNavigator} a[href$="topic=understand"]').focus()`);
    await key('Enter', 13);
    await waitFor(`document.querySelector('#learn-understand') && location.search.includes('topic=understand')`);
    await evaluate(`history.back()`);
    await waitFor(`location.search.includes('view=tools') && document.querySelector('.financial-resource-center')`);
    await evaluate(`history.forward()`);
    await waitFor(`location.search.includes('topic=understand') && document.querySelector('#learn-understand')`);
  }
  const centerPath = '/financial-aid?view=tools';
  await responsive(centerPath, 'resource-center');
  await responsive(centerPath + '&q=income+certificate&country=kz', 'resource-center-kazakhstan');
  await responsive(centerPath + '&q=pension+allowance', 'resource-center-allowance');
  await responsive(centerPath + '&category=external', 'resource-center-external');
  await responsive(centerPath + '&q=xyzunmatched', 'resource-center-empty');
  await responsive('/financial-aid?view=translations', 'public-aid-translations');
  const quickViewTitle = `document.querySelector('#resource-quick-view-title')?.textContent`;
  const snapshot = () => evaluate(`[
    location.href, document.querySelector('main').scrollTop,
    document.querySelector('#resource-results').getBoundingClientRect().height
  ]`);
  const waitForQuickView = async title => {
    await waitFor(`document.querySelector('.resource-quick-view:modal') &&
      ${quickViewTitle} === ${JSON.stringify(title)} &&
      getComputedStyle(document.querySelector('.resource-quick-view')).opacity === '1'`);
    assert.equal(await evaluate(`document.querySelectorAll('dialog:modal').length`), 1);
    assert.ok(await evaluate(`document.activeElement.matches('.quick-view-close')`));
    assert.ok(await evaluate(`(() => {
      const box = document.querySelector('.resource-quick-view').getBoundingClientRect();
      return box.top > 0 && box.left > 0 && box.right < innerWidth && box.bottom < innerHeight;
    })()`), 'Quick View fits inside the viewport');
  };
  const centerScreenshot = async (name, scheme, width) => {
    const png = await cdp('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(out, `${name}-${scheme}-${width}.png`), Buffer.from(png.data, 'base64'));
  };
  const clickAt = async (x, y) => {
    await cdp('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 });
    await cdp('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 });
  };
  for (const scheme of ['light', 'dark']) {
    await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }] });
    for (const width of [320, 375, 768, 1280]) {
      await cdp('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
      await navigate(centerPath + '&category=documents');
      for (let i = 0; i < 24; i++) {
        await key('Tab', 9);
        if (await evaluate(`document.activeElement.id === 'resource-query'`)) break;
      }
      assert.ok(await evaluate(`document.activeElement.id === 'resource-query' && getComputedStyle(document.activeElement).outlineStyle !== 'none'`));
      await cdp('Input.insertText', { text: 'income certificate' });
      await key('Tab', 9);
      assert.ok(await evaluate(`document.activeElement.id === 'resource-country'`));
      await key('Home', 36);
      await key('ArrowDown', 40);
      assert.equal(await evaluate(`document.activeElement.value`), 'kz');
      await key('Tab', 9);
      assert.equal(await evaluate(`document.activeElement.textContent.trim()`), 'Search');
      await key('Enter', 13);
      await waitFor(`document.readyState === 'complete' && location.search.includes('country=kz') && location.hash === '#resource-results' && document.querySelector('#resource-kz-employment-certificate')`);
      assert.ok(await evaluate(`document.querySelector('#resource-results').getBoundingClientRect().top < innerHeight`), 'Search reveals results without scrolling manually');
      assert.ok(await evaluate(`!document.querySelector('#resource-br-income-withholding') && document.querySelector('#resource-kz-employment-certificate [lang="ru"]').textContent.includes('заработной платы')`));
      await evaluate(`document.querySelector('#resource-kz-employment-certificate').focus()`);
      const filteredGrid = await snapshot();
      await key('Enter', 13);
      await waitForQuickView('Employer certificate of employment and salary');
      assert.deepEqual(await snapshot(), filteredGrid);
      assert.ok(await evaluate(`document.querySelector('.quick-view-detail').innerText.includes('Confirm with Minerva Financial Aid') &&
        document.querySelector('.quick-view-detail [lang="ru"]') && !document.querySelector('#resource-results details')`));
      await centerScreenshot('quick-view-kazakhstan', scheme, width);
      if (width === 320) {
        const closeTop = await evaluate(`document.querySelector('.quick-view-close').getBoundingClientRect().top`);
        await cdp('Input.dispatchMouseEvent', { type: 'mouseWheel', x: 150, y: 490, deltaX: 0, deltaY: 620 });
        await waitFor(`document.querySelector('.resource-quick-view').scrollTop > 150`);
        assert.equal(await evaluate(`document.querySelector('.quick-view-close').getBoundingClientRect().top`), closeTop);
        assert.deepEqual(await snapshot(), filteredGrid);
      }
      await key('Escape', 27);
      await waitFor(`!document.querySelector('dialog').open && document.activeElement.id === 'resource-kz-employment-certificate'`);
      assert.deepEqual(await snapshot(), filteredGrid);
      assert.ok(await evaluate(`document.querySelector('#resource-query').value === 'income certificate' &&
        document.querySelector('#resource-country').value === 'kz' &&
        document.querySelector('.resource-categories [aria-current]').textContent === 'Documents'`));
      await evaluate(`document.querySelector('.resource-clear').focus()`);
      await key('Enter', 13);
      await waitFor(`document.readyState === 'complete' && location.search === '?view=tools'`);
      await evaluate(`document.querySelector('.resource-categories a[href*="category=external"]').focus()`);
      await key('Enter', 13);
      await waitFor(`document.readyState === 'complete' && document.querySelector('.resource-categories a[aria-current][href*="category=external"]')`);
      assert.ok(await evaluate(`!document.querySelector('#resource-deepl').innerText.includes('Confidential') &&
        !document.querySelector('#resource-deepl').querySelector('a, details')`));
      const [x, y] = await evaluate(`(() => {
        const box = document.querySelector('#resource-deepl .resource-icon').getBoundingClientRect();
        return [box.x + box.width / 2, box.y + box.height / 2];
      })()`);
      const externalGrid = await snapshot();
      await clickAt(x, y);
      await waitForQuickView('DeepL document translation');
      assert.deepEqual(await snapshot(), externalGrid);
      assert.ok(await evaluate(`(() => {
        document.querySelector('#resource-query').focus();
        return document.activeElement.matches('.quick-view-close') &&
          document.querySelector('.quick-view-content').innerText.includes('Keep real financial records out of online translators');
      })()`), 'The modal makes the page inert');
      await centerScreenshot('quick-view-deepl', scheme, width);
      await key('Tab', 9, 8);
      assert.ok(await evaluate(`document.activeElement.matches('.reference-sources li:last-child a')`));
      await key('Tab', 9);
      assert.ok(await evaluate(`document.activeElement.matches('.quick-view-close')`));
      await key('Tab', 9);
      assert.ok(await evaluate(`document.activeElement.matches('.quick-view-action a[href="https://www.deepl.com/en/translator/files"][target="_blank"]') &&
        document.activeElement.relList.contains('noopener') && document.activeElement.relList.contains('noreferrer')`));
      await clickAt(2, 2);
      await waitFor(`!document.querySelector('dialog').open && document.activeElement.id === 'resource-deepl'`);
      assert.deepEqual(await snapshot(), externalGrid);
      await key('Enter', 13);
      await waitForQuickView('DeepL document translation');
      await key('Enter', 13);
      await waitFor(`!document.querySelector('dialog').open && document.activeElement.id === 'resource-deepl'`);
      await navigate(centerPath + '&q=xyzunmatched');
      assert.ok(await evaluate(`document.querySelector('#resource-results').textContent.includes('No matching resources found.')`));
      await evaluate(`document.querySelector('#resource-results a').focus()`);
      await key('Enter', 13);
      await waitFor(`document.readyState === 'complete' && location.search === '?view=tools'`);
      await evaluate(`document.querySelector('.resource-shortcut[data-resource="allowance"]').focus()`);
      await key('Enter', 13);
      await waitForQuickView('Allowance');
      assert.ok(await evaluate(`document.querySelector('.quick-view-definition') &&
        document.querySelectorAll('.quick-view-detail .plain-list li').length === 4`));
      await centerScreenshot('quick-view-allowance', scheme, width);
      if (width === 320) {
        await cdp('Input.dispatchMouseEvent', { type: 'mouseWheel', x: 150, y: 490, deltaX: 0, deltaY: 580 });
        await waitFor(`document.querySelector('.resource-quick-view').scrollTop > 0`);
      }
      await key('Escape', 27);
      await waitFor(`!document.querySelector('dialog').open && document.activeElement.matches('.resource-shortcut[data-resource="allowance"]')`);
      await evaluate(`document.querySelector('.financial-resource-center a[href*="topic=understand"]').focus()`);
      await key('Enter', 13);
      await waitFor(`document.readyState === 'complete' && document.querySelector('#learn-understand')`);
    }
  }
  await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  await navigate(centerPath);
  await evaluate(`document.querySelector('.resource-shortcut[data-resource="allowance"]').focus()`);
  await key('Enter', 13);
  await waitForQuickView('Allowance');
  assert.ok(await evaluate(`(() => {
    const dialog = document.querySelector('dialog');
    return getComputedStyle(dialog).transitionDuration === '0s' &&
      getComputedStyle(dialog, '::backdrop').transitionDuration === '0s';
  })()`));
  await key('Escape', 27);
  await waitFor(`!document.querySelector('dialog').open`);
  await navigate('/financial-aid?view=currency');
  await waitFor(`document.querySelector('#demo-converter:not([hidden])')`);
  await evaluate(`document.querySelector('#demo-amount').value = '90'; document.querySelector('#demo-convert').click()`);
  assert.ok(await evaluate(`document.querySelector('#demo-result').textContent.includes('100.00 USD')`));
  await evaluate(`document.querySelector('#demo-amount').value = '-1'; document.querySelector('#demo-convert').click()`);
  assert.equal(await evaluate(`document.querySelector('#demo-amount').getAttribute('aria-invalid')`), 'true');
  await navigate('/financial-aid?view=documents');
  await evaluate(`document.querySelector('#income-tax summary').focus()`);
  await key('Enter', 13);
  await waitFor(`document.body.innerText.includes('past two years')`);

  await cdp('Page.navigate', { url: origin + '/_mock/configure' });
  await waitFor(`location.pathname === '/auth/login' && document.readyState === 'complete' && document.querySelector('form[action="/auth/google"]')`);
  await submit({}, '/records', 'form[action="/auth/google"]');
  await waitFor(`document.body.innerText.includes('Fictional Family')`);
  await submit({}, '/records', 'form[action="/auth/drive"]');
  await submit({}, '/records', 'form[action="/records/initialize"]');
  await navigate('/records/year/new');
  await submit({ start: '2025' }, '/records');
  await navigate('/records/year/new');
  await submit({ start: '2026' }, '/records');
  const cabinet = await evaluate(`location.pathname + location.search`);
  const add = await evaluate(`[...document.querySelectorAll('a')].find(a => a.textContent === 'Add document').getAttribute('href')`);
  await responsive(add, 'cabinet-document-form');
  await cdp('Emulation.setDeviceMetricsOverride', { width: 375, height: 900, deviceScaleFactor: 1, mobile: false });
  await evaluate(`(() => {
    const form = document.querySelector('[data-cabinet-upload]');
    form.elements.title.value = 'Fictional Income Statement';
    form.elements.country.value = 'Kazakhstan';
    const files = new DataTransfer();
    files.items.add(new File(['%PDF-1.7\\nSynthetic\\n%%EOF\\n'], 'fictional.pdf', {type: 'application/pdf'}));
    form.elements.original.files = files.files;
  })()`);
  await evaluate(`document.querySelector('[data-cabinet-upload]').requestSubmit()`);
  await waitFor(`location.pathname === '/records' && document.body.innerText.includes('Fictional Income Statement')`);
  await responsive(cabinet, 'cabinet');
  await evaluate(`document.querySelector('[data-cabinet-dialog]').focus()`);
  await key('Enter', 13);
  await waitFor(`document.querySelector('.cabinet-dialog').open`);
  assert.equal(await evaluate(`document.activeElement.textContent`), 'Close');
  assert.ok(await evaluate(`document.querySelector('.cabinet-dialog').innerText.includes('Translation not added')`));
  await key('Escape', 27);
  await waitFor(`!document.querySelector('.cabinet-dialog').open && document.activeElement.matches('[data-cabinet-dialog]')`);
  const compare = await evaluate(`document.querySelector('a[href$="/compare"]').getAttribute('href')`);
  await responsive(compare, 'cabinet-compare');
  await navigate(cabinet);
  await cdp('Network.enable');
  await cdp('Network.emulateNetworkConditions', { offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0 });
  await waitFor(`!document.getElementById('offline-notice').hidden`);
  await cdp('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  await evaluate(`document.querySelector('.inline-form').requestSubmit()`);
  await waitFor(`location.pathname === '/' && document.querySelector('a[href="/auth/login"]')`);
  console.log(`PASS: public guidance, Resource Center, mock cabinet onboarding, PDF upload, keyboard Quick View, responsive forms and comparison, offline state, and sign-out. Screenshots: ${out}`);
} finally {
  socket?.close();
  chrome?.kill();
  server.kill();
}
