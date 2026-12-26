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
const server = spawn(python, ['tests/browser_cabinet_server.py', String(port), '--intercept-google-origin'], {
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
  let cancelMockConsent = true;
  let mockAuthorizations = 0;
  const pending = new Map();
  socket.onmessage = event => {
    const message = JSON.parse(event.data);
    if (message.method === 'Fetch.requestPaused') {
      const { request, requestId } = message.params;
      const consent = request.url.startsWith('https://consent.example.test/');
      if (!consent) mockAuthorizations++;
      const params = new URL(request.url).searchParams;
      if (cancelMockConsent) params.set('cancel', '1');
      void cdp('Fetch.fulfillRequest', {
        requestId, responseCode: 302,
        responseHeaders: [{ name: 'Location', value: (cancelMockConsent && !consent
          ? 'https://consent.example.test/authorize?' : origin + '/_mock/google?') + params }],
      });
      return;
    }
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
    const result = await cdp('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
      .catch(error => { throw new Error(`Evaluation failed: ${expression}`, { cause: error }); });
    assert.ok(!result.exceptionDetails, JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const waitFor = async (expression, timeout = 4000) => {
    const deadline = Date.now() + timeout;
    while (Date.now() < deadline) {
      try {
        if (await evaluate(expression)) return;
      } catch (error) {
        if (!/target navigated|context was destroyed|Cannot find context/i.test(error.cause?.message ?? '')) throw error;
      }
      await pause(50);
    }
    const state = await evaluate(`(() => {
      const url = new URL(location.href);
      for (const key of [...url.searchParams.keys()]) {
        if (!['view', 'topic', 'category'].includes(key)) url.searchParams.set(key, '[redacted]');
      }
      const active = document.activeElement;
      const dialog = document.querySelector('.resource-quick-view');
      return {
        url: url.href, readyState: document.readyState, width: innerWidth,
        focus: active && [active.tagName, active.id, active.className, active.dataset.resource],
        dialogOpen: dialog?.open, closeHandled: dialog?.closeHandled,
        guideLink: document.querySelector('.financial-resource-center .aid-back')?.getAttribute('href'),
        learningSection: document.querySelector('.aid-learning')?.id ?? null,
        main: !!document.querySelector('main')
      };
    })()`).catch(error => ({ diagnosticError: error.message }));
    assert.fail(`Browser condition timed out: ${expression}\n${JSON.stringify(state)}`);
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
  await cdp('Fetch.enable', { patterns: [
    { urlPattern: 'https://accounts.google.com/*' }, { urlPattern: 'https://consent.example.test/*' },
  ] });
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
        if (page === '/') assert.deepEqual(await evaluate(`[...document.querySelectorAll('.home-path, .home-records a')].map(a => a.getAttribute('href'))`), ['/guide', '/financial-aid', '/auth/login']);
        if (name === 'aid-step') {
          const active = width >= 850 ? '.workspace-sidebar' : '.workspace-mobile';
          assert.ok(await evaluate(`document.querySelector('${active}').getBoundingClientRect().width > 0`));
        }
        if (page === '/') assert.ok(await evaluate(`document.querySelector('.site-header [data-tour-start]').getClientRects().length`));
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
  for (const page of ['/', '/guide', '/financial-aid', '/auth/login', '/deadlines', '/resources', '/help']) await responsive(page);
  async function key(name, code, modifiers = 0) {
    await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: name, code: name, windowsVirtualKeyCode: code, modifiers,
      ...(name === 'Enter' ? { text: '\r', unmodifiedText: '\r' } : {}) });
    await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: name, code: name, windowsVirtualKeyCode: code, modifiers });
  }
  const tourTitle = title => waitFor(`document.readyState === 'complete' &&
    document.querySelector('#family-tour')?.matches(':popover-open') &&
    document.querySelector('#tour-title').textContent === ${JSON.stringify(title)}`);
  const tourTarget = async () => {
    await key('Tab', 9, 8);
    assert.ok(await evaluate(`document.activeElement.matches('.tour-target')`));
    await key('Enter', 13);
  };
  const capture = async name => {
    const png = await cdp('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(out, `${name}.png`), Buffer.from(png.data, 'base64'));
  };
  for (const scheme of ['light', 'dark']) {
    await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }] });
    for (const width of [375, 1280]) {
      await cdp('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
      await navigate('/');
      await evaluate(`document.querySelector('[data-tour-start]').focus()`);
      await key('Enter', 13);
      await tourTitle('Explore Admissions');
      await capture(`tour-home-${scheme}-${width}`);
      if (width === 1280) {
        const [x, y] = await evaluate(`(() => {
          const target = document.querySelector('.tour-target').getBoundingClientRect();
          return [target.x + target.width / 2, target.y + target.height / 2];
        })()`);
        await clickAt(x, y);
      } else {
        await tourTarget();
      }
      await tourTitle('Choose an admissions question');
      await capture(`tour-admissions-${scheme}-${width}`);
      await evaluate('window.__beforeTourReload = true');
      await cdp('Page.reload');
      await waitFor(`!window.__beforeTourReload && document.readyState === 'complete'`);
      await tourTitle('Choose an admissions question');
      await tourTarget();
      await tourTitle('Open Financial Aid');
      await evaluate(`document.querySelector('[data-tour-back]').click()`);
      await tourTitle('Choose an admissions question');
      await tourTarget();
      await tourTitle('Open Financial Aid');
      await tourTarget();
      await tourTitle('Find the cost example');
      await tourTarget();
      await tourTitle('Explore student expenses');
      await tourTarget();
      await tourTitle('See what the student pays');
      assert.ok(await evaluate(`!document.querySelector('#cost-student').hidden`));
      await capture(`tour-cost-${scheme}-${width}`);
      if (width === 1280) {
        await evaluate(`document.querySelector('[data-tour-next]').click()`);
        await waitFor(`!sessionStorage.getItem('family-hub-tour') && document.activeElement.matches('[data-tour-start]')`);
        await evaluate(`document.querySelector('[data-tour-start]').click()`);
      } else {
        await evaluate(`document.querySelector('[data-tour-restart]').click()`);
      }
      await tourTitle('Explore Admissions');
      await key('Escape', 27);
      await waitFor(`!document.querySelector('#family-tour').matches(':popover-open') && !document.querySelector('.tour-target') &&
        document.activeElement.matches('[data-tour-start]') && !sessionStorage.getItem('family-hub-tour')`);
      await evaluate(`document.querySelector('[data-tour-start]').click(); document.querySelector('[data-tour-skip]').click()`);
      await waitFor(`!document.querySelector('#family-tour').matches(':popover-open')`);
    }
  }
  await navigate('/');
  await key('Tab', 9);
  assert.ok(await evaluate(`document.activeElement.classList.contains('skip-link')`));
  await key('Enter', 13);
  assert.ok(await evaluate(`document.activeElement.id === 'main-content'`));
  assert.ok(await evaluate(`!document.querySelector('.context-help')`));

  for (const topic of ['understand', 'student', 'school', 'parent', 'documents', 'next']) {
    await responsive('/guide?topic=' + topic, 'admissions-' + topic);
    assert.ok(await evaluate(`document.querySelector('.topic-return[href="/guide"]') && !document.querySelector('.workspace-sidebar, .question-index')`));
  }
  for (const topic of ['understand', 'process', 'role', 'forms', 'offer']) {
    await responsive('/financial-aid?view=learn&topic=' + topic, 'aid-learn-' + topic);
    assert.ok(await evaluate(`document.querySelector('.topic-return[href="/financial-aid"]') && !document.querySelector('.workspace-sidebar, .question-index')`));
  }
  await responsive('/financial-aid?view=cost', 'aid-cost');
  await responsive('/financial-aid?view=arrival', 'aid-arrival');
  for (const scheme of ['light', 'dark']) {
    await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }, { name: 'prefers-reduced-motion', value: 'reduce' }] });
    for (const width of [320, 375, 768, 1280]) {
      await cdp('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
      await navigate('/financial-aid?view=cost');
      const [x, y] = await evaluate(`(() => {
        const arc = document.querySelector('[data-arc="student"]');
        const point = arc.getPointAtLength(arc.getTotalLength() / 2).matrixTransform(arc.getScreenCTM());
        return [point.x, point.y];
      })()`);
      if (width < 768) {
        await cdp('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
        await cdp('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
      } else {
        await clickAt(x, y);
      }
      await waitFor(`!document.querySelector('#cost-student').hidden && document.querySelector('#cost-bill').hidden &&
        document.querySelector('[data-choice="student"]').getAttribute('aria-pressed') === 'true'`);
      await capture(`aid-cost-student-${scheme}-${width}`);
      await evaluate(`document.querySelector('[data-choice="bill"]').focus()`);
      await key('Enter', 13);
      await waitFor(`!document.querySelector('#cost-bill').hidden && document.querySelector('#cost-student').hidden`);
      await capture(`aid-cost-bill-${scheme}-${width}`);
      await evaluate(`document.querySelector('[data-choice="student"]').click(); document.querySelector('.cost-donut').scrollIntoView({block: 'center'})`);
      const [billX, billY] = await evaluate(`(() => {
        const arc = document.querySelector('[data-arc="bill"]');
        const point = arc.getPointAtLength(arc.getTotalLength() / 2).matrixTransform(arc.getScreenCTM());
        return [point.x, point.y];
      })()`);
      await clickAt(billX, billY);
      await waitFor(`!document.querySelector('#cost-bill').hidden && document.querySelector('#cost-student').hidden`);
      await navigate('/financial-aid?view=learn&topic=offer');
      await evaluate(`document.querySelector('[data-choice="wages"]').focus()`);
      await key('Enter', 13);
      await waitFor(`!document.querySelector('#fund-wages').hidden && document.querySelector('.bill-equation').innerText.includes('$28,350') &&
        !document.querySelector('.bill-equation').innerText.includes('$5,000')`);
      await capture(`aid-funding-wages-${scheme}-${width}`);
      await evaluate(`document.querySelector('[data-choice="family"]').focus()`);
      await key('Enter', 13);
      await waitFor(`!document.querySelector('#fund-family').hidden && document.querySelector('#fund-family').innerText.includes('$28,950')`);
      await capture(`aid-funding-family-${scheme}-${width}`);
      await navigate('/financial-aid?view=arrival');
      assert.equal(await evaluate(`document.querySelectorAll('.arrival-grid details').length`), 9);
      await evaluate(`document.querySelectorAll('.arrival-grid summary')[4].focus()`);
      await key('Enter', 13);
      await waitFor(`document.querySelector('.arrival-grid details[open]').innerText.includes('$15')`);
      await capture(`aid-arrival-open-${scheme}-${width}`);
      await navigate('/financial-aid?view=translations');
      await evaluate(`document.querySelectorAll('.document-annotation summary')[1].focus()`);
      await key('Enter', 13);
      await waitFor(`document.querySelector('.document-annotation[open]').innerText.includes('stated in tenge')`);
      await capture(`aid-document-annotation-${scheme}-${width}`);
    }
  }
  const centerPath = '/financial-aid?view=tools';
  const dictionaryPath = centerPath + '&category=terms';
  const efcSummary = '#resource-efc > summary';
  const efcState = `(() => {
    const summary = document.querySelector('${efcSummary}');
    const rect = summary?.getBoundingClientRect();
    const x = rect ? rect.left + rect.width / 2 : null;
    const y = rect ? rect.top + rect.height / 2 : null;
    const hit = rect ? document.elementFromPoint(x, y) : null;
    return {
      search: location.search, hash: location.hash, ready: document.readyState,
      focused: document.activeElement === summary, activeTag: document.activeElement?.tagName,
      activeId: document.activeElement?.id, hitsSummary: Boolean(summary && hit && summary.contains(hit)),
      hitTag: hit?.tagName, hitId: hit?.id, x, y,
      title: summary?.querySelector('strong')?.textContent,
      open: summary?.parentElement.open,
    };
  })()`;
  /** Verify the native summary exposes the same state as its parent details element. */
  const assertEfcExpansion = async expanded => {
    await waitFor(`document.querySelector('${efcSummary}')?.parentElement.open === ${expanded}`);
    const { result: { objectId } } = await cdp('Runtime.evaluate', {
      expression: `document.querySelector('${efcSummary}')`,
    });
    try {
      const { nodes: [summary] } = await cdp('Accessibility.getPartialAXTree', { objectId, fetchRelatives: false });
      assert.equal(summary?.ignored, false, 'EFC summary is exposed in the accessibility tree');
      assert.equal(summary.properties?.find(property => property.name === 'expanded')?.value.value, expanded,
        'EFC accessibility expansion matches the DOM');
    } finally {
      await cdp('Runtime.releaseObject', { objectId });
    }
  };
  await responsive(dictionaryPath, 'resource-center-terminology');
  for (const scheme of ['light', 'dark']) {
    await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }] });
    for (const width of [320, 375, 768, 1280]) {
      await cdp('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
      await navigate(dictionaryPath);
      await evaluate(`document.querySelector('#dictionary-query').value = 'EfC'; document.querySelector('#dictionary-query').focus()`);
      await key('Enter', 13);
      try {
        // Fragment navigation can reset focus after the summary has appeared in the DOM.
        await waitFor(`document.readyState === 'complete' && location.hash === '#dictionary-title' &&
          document.querySelector('#dictionary-query')?.defaultValue === 'EfC' &&
          document.querySelector('${efcSummary}')`);
        await evaluate(`(() => {
          const summary = document.querySelector('${efcSummary}');
          summary.scrollIntoView({ block: 'center', behavior: 'instant' });
          summary.focus({ preventScroll: true });
        })()`);
        const target = await evaluate(efcState);
        assert.equal(target.title, 'Expected Family Contribution (EFC)');
        assert.ok(target.focused && target.hitsSummary, 'EFC summary is focused and reachable');
        assert.equal(target.open, false, 'EFC starts collapsed');
        await key('Enter', 13);
        await assertEfcExpansion(true);
        await capture(`terminology-expanded-${scheme}-${width}`);
        const clickTarget = await evaluate(efcState);
        assert.ok(clickTarget.hitsSummary, 'EFC summary is visible and reachable before clicking');
        await clickAt(clickTarget.x, clickTarget.y);
        await assertEfcExpansion(false);
      } catch (error) {
        const state = await evaluate(efcState).catch(() => null);
        console.error(`EFC disclosure (${scheme}, ${width}px): ${JSON.stringify(state)}`);
        throw error;
      }
      await navigate(dictionaryPath + '&q=hello');
      await evaluate(`document.querySelector('[name="dictionary"]').focus()`);
      await key('Enter', 13);
      await waitFor(`document.querySelector('.dictionary-external a[href="https://en.wiktionary.org/wiki/hello"]')`);
      await capture(`terminology-external-mock-${scheme}-${width}`);
      assert.ok(await evaluate(`document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth`));
    }
  }
  await responsive(centerPath, 'resource-center');
  await responsive(centerPath + '&q=income+certificate&country=kz', 'resource-center-kazakhstan');
  await responsive(centerPath + '&q=pension+allowance', 'resource-center-allowance');
  await responsive(centerPath + '&category=external', 'resource-center-external');
  await responsive(centerPath + '&category=funding', 'resource-center-scholarships');
  await checkScholarshipExplorer();
  await responsive(centerPath + '&category=funding&section=websites', 'scholarship-websites');

  async function checkScholarshipExplorer() {
    const table = '#resource-results table.scholarships';
    const rows = () => evaluate(`[...document.querySelectorAll('${table} tbody tr')].map(row => {
      const [resource, kind, group, reviewed] = row.cells;
      const details = resource.querySelector('details');
      const link = details.querySelector('a');
      return {
        label: details.querySelector('summary').textContent.trim(),
        kind: kind.textContent.trim(), group: group.textContent.trim(),
        url: link.getAttribute('href'), reviewed: reviewed.textContent.trim(),
        text: details.textContent, open: details.open,
        safe: link.protocol === 'https:' && link.target === '_blank' &&
          link.relList.contains('noopener') && link.relList.contains('noreferrer')
      };
    })`);
    async function search({ q = '', group = '', kind = '', sort = 'label' }) {
      // Wait for a new GET response even when the result count stays the same.
      await evaluate(`(() => {
        const form = document.querySelector('#resource-query').form;
        for (const [name, value] of Object.entries(${JSON.stringify({ q, group, kind, sort })})) {
          form.elements.namedItem(name).value = value;
        }
        window.explorerSubmitting = true;
        form.querySelector('button[type=submit]').focus();
      })()`);
      await key('Enter', 13);
      await waitFor(`!window.explorerSubmitting && document.readyState === 'complete' &&
        document.querySelector('#explorer-title')`);
      return rows();
    }

    const awards = await rows();
    assert.equal(awards.length, 3);
    assert.ok(awards.every(row => row.safe && row.text.includes('Verified December 25, 2026')));
    assert.ok(awards.some(row => row.reviewed.includes('Closed') && row.group === '$20,000'));
    await evaluate("document.querySelector('.scholarship-panel nav a:last-child').focus()");
    await key('Enter', 13);
    await waitFor("document.querySelector('input[name=section]')?.value === 'websites'");
    const all = await rows();
    const atlas = all.filter(row => row.text.includes('Source: ATLAS'));
    const directory = JSON.parse(fs.readFileSync(path.join(root, 'parenthub/scholarship_sources.json'), 'utf8'));
    const byLabel = (a, b) => a.label.localeCompare(b.label);
    assert.equal(all.length, 32);
    assert.equal(atlas.length, 32);
    assert.deepEqual(atlas.map(({ label, kind, url }) => ({ label, kind, url })).sort(byLabel),
      Object.values(directory).flat().sort(byLabel));
    assert.ok(all.every(row => row.safe && !row.open), 'Safe links in initially collapsed disclosures');
    assert.ok(atlas.every(row => row.reviewed.includes('December 10, 2026') && !row.text.includes('$20,000')));
    const labels = results => results.map(row => row.label);
    const alphabetical = labels(all).sort((a, b) => a.toLowerCase() < b.toLowerCase() ? -1 : 1);
    assert.deepEqual(labels(all), alphabetical);
    assert.deepEqual(labels(await search({ sort: '-label' })), alphabetical.reverse());
    const us = await search({ group: 'United States', kind: 'Search platform' });
    assert.ok(us.length >= 8 && us.every(row => row.group === 'United States' && row.kind === 'Search platform'));
    await evaluate("document.querySelector('[aria-label=\"Remove United States\"]').focus()");
    await key('Enter', 13);
    await waitFor("!document.querySelector('[aria-label=\"Remove United States\"]') && document.querySelector('select[name=kind]')?.value === 'Search platform'");
    assert.deepEqual(await search({ kind: 'Guide', q: 'Fastweb' }), []);
    assert.ok(await evaluate(`document.querySelector('#resource-results').innerText.includes('No matching scholarships')`));
    assert.deepEqual(labels(await search({ q: 'fastWEB' })), ['Fastweb']);

    for (const width of [375, 1280]) {
      await cdp('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
      const stacked = await evaluate(`(() => {
        const [first, second] = document.querySelector('${table} tbody tr').cells;
        first.querySelector('summary').focus();
        return second.getBoundingClientRect().top >= first.getBoundingClientRect().bottom;
      })()`);
      assert.equal(stacked, width === 375, `Scholarship cell layout at ${width}px`);
      await key('Enter', 13);
      await waitFor(`document.querySelector('${table} details[open] a')?.getClientRects().length`);
      await key('Tab', 9);
      assert.equal(await evaluate('document.activeElement.href'), 'https://www.fastweb.com/');
      assert.ok(await evaluate(`document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth`));
      await key('Tab', 9, 8);
      assert.ok(await evaluate(`document.activeElement.matches('${table} summary:focus-visible')`));
      await key('Enter', 13);
      await waitFor(`document.querySelector('${table} details:not([open])')`);
    }
  }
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
  /** Wait for the app's queued close handler before moving focus again. */
  async function dismissQuickView(action, expectedFocus) {
    // Chrome can restore focus and clear open before dispatching close.
    await evaluate(`(() => {
      const dialog = document.querySelector('.resource-quick-view');
      dialog.closeHandled = false;
      dialog.addEventListener('close', () => { dialog.closeHandled = true; }, { once: true });
    })()`);
    await action();
    await waitFor(`document.querySelector('.resource-quick-view:not([open])')?.closeHandled &&
      document.activeElement.matches(${JSON.stringify(expectedFocus)})`);
  }
  const centerScreenshot = async (name, scheme, width) => {
    const png = await cdp('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(out, `${name}-${scheme}-${width}.png`), Buffer.from(png.data, 'base64'));
  };
  async function clickAt(x, y) {
    await cdp('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 });
    await cdp('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 });
  }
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
      await dismissQuickView(() => key('Escape', 27), '#resource-kz-employment-certificate');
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
      await dismissQuickView(() => clickAt(2, 2), '#resource-deepl');
      assert.deepEqual(await snapshot(), externalGrid);
      await key('Enter', 13);
      await waitForQuickView('DeepL document translation');
      await dismissQuickView(() => key('Enter', 13), '#resource-deepl');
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
      await dismissQuickView(() => key('Escape', 27), '.resource-shortcut[data-resource="allowance"]');
      await evaluate(`document.querySelector('.financial-resource-center a[href*="topic=understand"]').focus()`);
      await key('Enter', 13);
      await waitFor(`location.pathname === '/financial-aid' &&
        new URLSearchParams(location.search).get('view') === 'learn' &&
        new URLSearchParams(location.search).get('topic') === 'understand' &&
        document.readyState === 'complete' && !!document.querySelector('#learn-understand')`);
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
  await dismissQuickView(() => key('Escape', 27), '.resource-shortcut[data-resource="allowance"]');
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
  await evaluate(`(() => {
    const form = document.querySelector('[data-google-authorization]');
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    if (form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))) {
      throw new Error('Repeated submission was not blocked');
    }
  })()`);
  await waitFor(`!document.querySelector('[data-authorization-status]').hidden &&
    !document.querySelector('[data-google-authorization] button').disabled`, 16000);
  await evaluate(`window.addEventListener('securitypolicyviolation', e => {
    if (e.effectiveDirective === 'form-action') document.body.dataset.blocked = 'true';
  }); document.querySelector('[data-google-authorization]').requestSubmit()`);
  await waitFor(`document.body.dataset.blocked || location.pathname === '/auth/google/callback'`);
  assert.equal(await evaluate(`document.body.dataset.blocked || ''`), '', 'CSP blocked provider redirect');
  await waitFor(`location.pathname === '/auth/google/callback' && document.body.innerText.includes('declined or restricted')`);
  assert.equal(mockAuthorizations, 1, 'Identity reached the intercepted Google origin in the same tab');
  await navigate('/auth/login');
  cancelMockConsent = false;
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
    const translation = new DataTransfer();
    translation.items.add(new File(['%PDF-1.7\\nFictional translation\\n%%EOF\\n'], 'fictional-translation.pdf', {type: 'application/pdf'}));
    form.elements.translation.files = translation.files;
  })()`);
  await evaluate(`document.querySelector('[data-cabinet-upload]').requestSubmit()`);
  await waitFor(`location.pathname === '/records' && document.body.innerText.includes('Fictional Income Statement')`);
  await responsive(cabinet, 'cabinet');
  await evaluate(`document.querySelector('[data-cabinet-dialog]').focus()`);
  await key('Enter', 13);
  await waitFor(`document.querySelector('.cabinet-dialog').open`);
  for (const scheme of ['light', 'dark']) {
    await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }] });
    await capture(`cabinet-bundle-${scheme}-375`);
  }
  assert.equal(await evaluate(`document.activeElement.textContent`), 'Close');
  assert.ok(await evaluate(`document.querySelector('.cabinet-dialog a[href$="/file/translation"]')`));
  await key('Escape', 27);
  await waitFor(`!document.querySelector('.cabinet-dialog').open && document.activeElement.matches('[data-cabinet-dialog]')`);
  const compare = await evaluate(`document.querySelector('a[href$="/compare"]').getAttribute('href')`);
  await responsive(compare, 'cabinet-compare');
  await navigate(cabinet);
  const removal = await evaluate(`document.querySelector('a[href$="/remove/original"]').getAttribute('href')`);
  await responsive(removal, 'cabinet-remove-original');
  await submit({}, '/records', 'form:has([name="operation"][value="trash"])');
  await waitFor(`document.body.innerText.includes('moved to Google Drive trash') &&
    !document.querySelector('.cabinet-file-links a[href$="/file/original"]')`);
  await cdp('Network.enable');
  await cdp('Network.emulateNetworkConditions', { offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0 });
  await waitFor(`!document.getElementById('offline-notice').hidden`);
  await cdp('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  await evaluate(`document.querySelector('.inline-form').requestSubmit()`);
  await waitFor(`location.pathname === '/' && document.querySelector('a[href="/auth/login"]')`);
  console.log(`PASS: public guidance, Resource Center, keyboard tour and Quick View, mocked Google redirect and cancellation, Drive setup, upload, trash, year comparison, offline state, and sign-out. Screenshots: ${out}`);
} finally {
  socket?.close();
  chrome?.kill();
  server.kill();
}
