import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { moodleChips, installPath, installCommand, matches, sortPlugins } from '../assets/app.js';

test('moodleChips expands ranges', () => {
  assert.deepEqual(moodleChips('5.0–5.3'), ['5.0', '5.1', '5.2', '5.3']);
  assert.deepEqual(moodleChips('4.5-5.0'), ['4.5', '5.0']);
  assert.deepEqual(moodleChips('5.1+'), ['5.1', '5.2', '5.3']);
  assert.deepEqual(moodleChips('5.2'), ['5.2']);
  assert.deepEqual(moodleChips('6.1–6.2'), ['6.1–6.2']);
  assert.deepEqual(moodleChips(''), []);
});

test('installPath maps frankenstyle types', () => {
  assert.equal(installPath('qtype_timeline'), 'question/type/timeline');
  assert.equal(installPath('quizaccess_examguard'), 'mod/quiz/accessrule/examguard');
  assert.equal(installPath('tool_turbo'), 'admin/tool/turbo');
  assert.equal(installPath('assignfeedback_quickclip'), 'mod/assign/feedback/quickclip');
  assert.equal(installPath('local_aibridge'), 'local/aibridge');
  assert.equal(installPath('newtype_x_y'), 'newtype/x_y');
});

test('installCommand copies the folder of a suite plugin', () => {
  assert.equal(installCommand({ component: 'tool_turbo', repo_url: 'https://github.com/F/moodle-tool_turbo' }),
    'git clone https://github.com/F/moodle-tool_turbo.git admin/tool/turbo');
  assert.equal(installCommand({ component: 'local_a', repo_url: 'https://github.com/F/Suite', path: 'a' }),
    'git clone https://github.com/F/Suite.git /tmp/Suite && cp -R /tmp/Suite/a local/a');
});

test('matches requires every search term', () => {
  const p = { title: 'Timeline', component: 'qtype_timeline', summary: 'Order events', category: 'Assessment', features: ['Drag and drop'] };
  assert.ok(matches(p, ''));
  assert.ok(matches(p, 'drag QTYPE'));
  assert.ok(!matches(p, 'drag proctor'));
});

test('sortPlugins orders by mode', () => {
  const list = [
    { title: 'b', maturity: 'beta', updated: '2026-12-01', _i: 0 },
    { title: 'a', maturity: 'stable', updated: '2026-11-01', _i: 1 },
    { title: 'c', maturity: 'alpha', updated: '2026-12-20', _i: 2, featured: true },
  ];
  assert.deepEqual(sortPlugins(list, 'alpha').map((p) => p.title), ['a', 'b', 'c']);
  assert.deepEqual(sortPlugins(list, 'updated').map((p) => p.title), ['c', 'b', 'a']);
  assert.deepEqual(sortPlugins(list, 'featured').map((p) => p.title), ['c', 'a', 'b']);
});

test('catalog ranges all expand to known branches', async () => {
  const data = JSON.parse(await readFile(new URL('../data/plugins.json', import.meta.url)));
  for (const p of data.plugins) {
    const chips = moodleChips(p.moodle);
    assert.ok(chips.length > 0 && chips.every((c) => /^\d\.\d$/.test(c)), `${p.slug}: ${p.moodle}`);
    assert.ok(installPath(p.component).includes('/'), p.component);
  }
});
