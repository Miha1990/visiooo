const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const code = fs.readFileSync(path.join(__dirname, '../../static/ai-knowledge.js'), 'utf8');

function setup() {
  const timers = [], label = {textContent: 'В очереди'}, bar = {value: 0};
  const error = {textContent: '', hidden: true}, form = {hidden: false};
  const button = {form};
  const row = {dataset: {trainingId: 'task-1', trainingStatus: 'queued'}, querySelector(selector) {
    return {'[data-training-label]': label, progress: bar, '[data-training-error]': error,
      'button[name="operation"]': button}[selector];
  }};
  const section = {dataset: {progressUrl: '/app/ai/knowledge/progress'}, querySelectorAll: () => [row]};
  const document = {hidden: false, querySelector: () => section};
  let response = {ok: true, status: 200, json: async () => ({tasks: [{id: 'task-1', status: 'done', label: 'Готово',
    cursor: 2, total: 2, progress: 100, proposed: 3, error: ''}]})};
  let calls = 0, reloads = 0;
  vm.runInNewContext(code, {document, location: {reload() {reloads++;}},
    setTimeout: fn => timers.push(fn), fetch: async (url, options) => {
      calls++; assert.equal(url, section.dataset.progressUrl); assert.equal(options.credentials, 'same-origin'); return response;
    }});
  return {document, label, bar, error, form, timers, row, button,
    get calls() {return calls;}, get reloads() {return reloads;}, set response(value) {response = value;},
    async tick() {await timers.shift()();}};
}

test('analysis progress updates without reloading or replacing edited knowledge forms', async () => {
  const state = setup();
  await state.tick();
  assert.equal(state.bar.value, 100);
  assert.match(state.label.textContent, /Предложений: 3/);
  assert.equal(state.form.hidden, true);
  assert.equal(state.row.dataset.trainingStatus, 'done');
  assert.equal(state.timers.length, 0);
  assert.equal(state.reloads, 0);
});

test('temporary errors preserve state and background tabs defer polling', async () => {
  const state = setup();
  state.document.hidden = true;
  await state.tick();
  assert.equal(state.calls, 0);
  state.document.hidden = false;
  state.response = {ok: false, status: 503};
  await state.tick();
  assert.equal(state.row.dataset.trainingStatus, 'queued');
  assert.equal(state.timers.length, 1);
  assert.equal(state.reloads, 0);
});

test('losing access stops progress polling', async () => {
  const state = setup();
  state.response = {ok: false, status: 403};
  await state.tick();
  assert.equal(state.timers.length, 0);
});

test('a failed chunk exposes resume while preserving the previous progress', async () => {
  const state = setup();
  state.response = {ok: true, status: 200, json: async () => ({tasks: [{id: 'task-1', status: 'failed', label: 'Ошибка',
    cursor: 1, total: 2, progress: 50, proposed: 1, error: 'Повторите анализ'}]})};
  await state.tick();
  assert.equal(state.bar.value, 50);
  assert.equal(state.error.hidden, false);
  assert.equal(state.button.value, 'training_retry');
  assert.equal(state.form.hidden, false);
  assert.equal(state.reloads, 0);
});
