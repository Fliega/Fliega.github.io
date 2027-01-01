// Journeys of visitors through the whole page, with the real index.html and the real catalog.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { Document, UIEvent, EventTarget, parse } from './dom.mjs';

const html = await readFile(new URL('../index.html', import.meta.url), 'utf8');
const catalog = JSON.parse(await readFile(new URL('../data/plugins.json', import.meta.url)));
let turn = 0;

const wait = (ms = 5) => new Promise((done) => { setTimeout(done, ms); });
const $ = (id) => document.getElementById(id);
const cards = () => $('grid').querySelectorAll('.card').map((c) => c.dataset.slug);
const send = (target, type, options = {}) => target.dispatchEvent(new UIEvent(type, { bubbles: true, cancelable: true, ...options }));
const search = async (words) => {
  $('q').value = words;
  send($('q'), 'input');
  await wait(80);
};

function set(name, value) {
  Object.defineProperty(globalThis, name, { configurable: true, writable: true, value });
}

// Opens the page as a visitor does. "answer" stands for the server, "clipboard" for the rights of the browser.
async function open({ search: query = '', hash = '', answer = () => ({ ok: true, json: async () => catalog }), clipboard = async () => {},
  command = true } = {}) {
  const page = new Document();
  page.documentElement.dataset.theme = 'dark';
  page.head.append(parse(page, '<meta name="theme-color" content="#0B0F19">'));
  page.body.append(parse(page, html.slice(html.indexOf('<body>') + 6, html.indexOf('</body>'))));
  page.execCommand = () => command;
  page.createRange = () => ({ selectNodeContents() {} });
  const place = { pathname: '/', search: query, hash };
  const saved = {};
  const copied = [];
  set('document', page);
  set('window', new EventTarget());
  set('location', place);
  set('history', {
    replaceState(a, b, address) {
      const url = new URL(address, 'https://fliega.com');
      Object.assign(place, { pathname: url.pathname, search: url.search, hash: url.hash });
    },
  });
  set('localStorage', { setItem: (k, v) => { saved[k] = v; } });
  set('navigator', { platform: 'Linux', clipboard: { writeText: async (text) => { await clipboard(text); copied.push(text); } } });
  set('getSelection', () => ({ removeAllRanges() {}, addRange() {} }));
  set('fetch', async (address, options) => answer(options));
  await import(`../assets/app.js?turn=${turn += 1}`);
  await wait();
  return { place, saved, copied };
}

const problems = [];
process.on('unhandledRejection', (e) => problems.push(e));
test.afterEach(() => {
  assert.deepEqual(problems.splice(0), []);
});

test('a visitor sees every plugin, and all counters agree', async () => {
  await open();
  const all = String(catalog.plugins.length);
  assert.equal(cards().length, catalog.plugins.length);
  assert.equal($('total-count').textContent, all);
  assert.equal($('stat-plugins').textContent, all);
  assert.equal($('result-line').textContent, `${all} plugins`);
  const numbers = $('pills').querySelectorAll('.n').map((n) => Number(n.textContent));
  assert.equal(numbers[0], numbers.slice(1).reduce((a, b) => a + b, 0));
});

test('each category shows as many cards as its number says', async () => {
  const { place } = await open();
  for (const key of ['assessment', 'security', 'ai', 'formats', 'admin']) {
    send($('pills').querySelector(`[data-cat="${key}"]`), 'click');
    const pill = $('pills').querySelector(`[data-cat="${key}"]`);
    assert.equal(pill.getAttribute('aria-selected'), 'true');
    assert.equal(cards().length, Number(pill.querySelector('.n').textContent), key);
    assert.equal(place.search, `?category=${key}`);
  }
});

test('search, nothing found, clear', async () => {
  const { place } = await open();
  await search('  CHEMISTRY   qtype ');
  assert.ok(cards().includes('moodle-qtype_unichem'));
  await search('<img src=x onerror=alert(1)>');
  assert.deepEqual(cards(), []);
  assert.equal($('empty').hidden, false);
  assert.equal($('result-line').querySelector('img'), null);
  send($('clear'), 'click');
  assert.equal(cards().length, catalog.plugins.length);
  assert.equal(place.search, '');
  assert.equal(document.activeElement, $('q'));
});

test('an address with category, words and order opens the same view', async () => {
  await open({ search: '?category=assessment&q=question&sort=alpha' });
  assert.equal($('q').value, 'question');
  assert.equal($('sort').value, 'alpha');
  assert.ok(cards().length > 1 && cards().length < catalog.plugins.length);
  await open({ search: '?category=__proto__&sort=nonsense' });
  assert.equal(cards().length, catalog.plugins.length);
});

test('details open from a card, close with Escape, and the focus goes back', async () => {
  const { place } = await open();
  const button = $('grid').querySelector('[data-open="moodle-qtype_timeline"]');
  button.focus();
  send(button, 'click');
  assert.equal($('drawer').hidden, false);
  assert.equal(place.hash, '#plugin=moodle-qtype_timeline');
  assert.match($('d-cmd').textContent, /question\/type\/timeline$/);
  send(document, 'keydown', { key: 'Escape' });
  assert.equal($('drawer').hidden, true);
  assert.equal(place.hash, '');
  assert.equal(document.activeElement, button);
});

test('links from listings open the right panel', async () => {
  await open({ hash: '#plugin=moodle-local_gradeflow' });
  assert.equal($('drawer').hidden, false);
  assert.equal($('d-component').textContent, 'local_gradeflow');
  await open({ hash: '#plugin=moodle-does_not_exist' });
  assert.equal($('drawer').hidden, true);
  assert.equal(cards().length, catalog.plugins.length);
});

test('a cut link with a lone percent sign shows the catalog', async () => {
  const { place } = await open({ hash: '#plugin=moodle%' });
  assert.equal(cards().length, catalog.plugins.length);
  assert.equal($('drawer').hidden, true);
  place.hash = '#plugin=%E0%A4%A';
  assert.doesNotThrow(() => send(window, 'hashchange'));
  place.hash = '#plugin=moodle-local_gradeflow';
  send(window, 'hashchange');
  assert.equal($('drawer').hidden, false);
});

test('the tab key stays inside of the panel', async () => {
  await open({ hash: '#plugin=moodle-tool_turbo' });
  $('d-issues').focus();
  send(document, 'keydown', { key: 'Tab' });
  assert.equal(document.activeElement, $('d-close'));
  send(document, 'keydown', { key: 'Tab', shiftKey: true });
  assert.equal(document.activeElement, $('d-issues'));
});

test('copy says "Copied" only when the command is on the clipboard', async () => {
  const { copied } = await open({ hash: '#plugin=moodle-tool_turbo' });
  send($('d-copy'), 'click');
  await wait();
  assert.equal(copied[0], $('d-cmd').textContent);
  assert.equal($('d-copy').textContent, 'Copied');

  await open({ hash: '#plugin=moodle-tool_turbo', clipboard: async () => { throw new Error('NotAllowedError'); }, command: false });
  send($('d-copy'), 'click');
  await wait();
  assert.equal($('d-copy').textContent, 'Selected');
});

test('the theme changes and is remembered', async () => {
  const { saved } = await open();
  send($('theme'), 'click');
  assert.equal(document.documentElement.dataset.theme, 'light');
  assert.equal(saved.theme, 'light');
  assert.equal($('theme').getAttribute('aria-label'), 'Switch to dark theme');
});

test('each card shows the drawing of its plugin, in the colours of the theme', async () => {
  await open();
  const check = (theme) => {
    for (const p of catalog.plugins) {
      const img = $('grid').querySelector(`[data-slug="${p.slug}"]`).querySelector('.card-drawing');
      if (p.drawing) assert.equal(img.getAttribute('src') ?? img.src, p.drawing[theme], p.slug);
      else assert.equal(img, null, p.slug);
    }
  };
  check('dark');
  send($('theme'), 'click');
  check('light');
});

test('a theme chosen during a search also reaches the cards that come back after it', async () => {
  await open();
  const slug = 'moodle-qtype_algebrapro';
  const before = $('grid').querySelector(`[data-slug="${slug}"]`);
  await search('atlas');
  assert.ok(!cards().includes(slug));
  send($('theme'), 'click');
  await search('');
  const after = $('grid').querySelector(`[data-slug="${slug}"]`);
  assert.equal(after, before);
  const img = after.querySelector('.card-drawing');
  assert.equal(img.getAttribute('src') ?? img.src, `assets/drawings/${slug}-light.svg`);
});

test('a refused, a broken and a missing catalog give a message', async () => {
  const answers = [() => ({ ok: false, status: 503 }), () => ({ ok: true, json: async () => JSON.parse('<html>') }), () => { throw new TypeError('offline'); }];
  for (const answer of answers) {
    await open({ answer });
    assert.match($('result-line').textContent, /could not be loaded/);
    assert.equal(cards().length, 0);
  }
});

test('typing or choosing a tab before the catalog is there does not say that nothing matches', async () => {
  let arrive;
  await open({ answer: () => new Promise((done) => { arrive = done; }) });
  assert.match($('result-line').textContent, /Loading/);
  await search('timeline');
  assert.equal($('empty').hidden, true);
  arrive({ ok: true, json: async () => catalog });
  await wait();
  assert.ok(cards().includes('moodle-qtype_timeline'));
  assert.ok(cards().length < catalog.plugins.length);
});

test('after a failed load a search does not replace the message', async () => {
  await open({ answer: () => ({ ok: false, status: 503 }) });
  await search('quiz');
  assert.match($('result-line').textContent, /could not be loaded/);
  assert.equal($('empty').hidden, true);
});

test('a server that hangs is given up', async () => {
  const usual = AbortSignal.timeout;
  AbortSignal.timeout = () => usual.call(AbortSignal, 20);
  try {
    await open({ answer: ({ signal }) => new Promise((done, fail) => {
      signal.addEventListener('abort', () => fail(signal.reason));
      setTimeout(done, 1000, { ok: false }).unref();
    }) });
    await wait(60);
    assert.match($('result-line').textContent, /could not be loaded/);
  } finally {
    AbortSignal.timeout = usual;
  }
});

test('each opened plugin is counted, from a card and from a link', async () => {
  await open();
  const counted = [];
  window.goatcounter = { count: (view) => counted.push(view) };
  send($('grid').querySelector('[data-open="moodle-qtype_timeline"]'), 'click');
  location.hash = '#plugin=moodle-local_gradeflow';
  send(window, 'hashchange');
  assert.deepEqual(counted.map((v) => [v.path, v.event]), [['plugin/qtype_timeline', true], ['plugin/local_gradeflow', true]]);
});

test('a plugin opened before the counter has loaded is counted once it is there', async () => {
  await open();
  const script = document.createElement('script');
  script.setAttribute('data-goatcounter', 'https://example.com/count');
  document.head.append(script);
  send($('grid').querySelector('[data-open="moodle-qtype_timeline"]'), 'click');
  const counted = [];
  window.goatcounter = { count: (view) => counted.push(view.path) };
  send(script, 'load');
  send(script, 'load');
  assert.deepEqual(counted, ['plugin/qtype_timeline']);
});

test('a blocked or failing counter does not disturb the page', async () => {
  await open({ hash: '#plugin=moodle-tool_turbo' });
  assert.equal($('drawer').hidden, false);
  await open();
  window.goatcounter = { count() { throw new Error('SecurityError'); } };
  send($('grid').querySelector('[data-open="moodle-qtype_timeline"]'), 'click');
  assert.equal($('drawer').hidden, false);
});
