import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { getArt, watchScreen } from '../../js/art-boot.js';
import { flush } from '../../js/util/clock.js';
import { packBytes, TEXT } from './pack-fixture.mjs';

const versionOf = (bytes) => createHash('sha256').update(bytes).digest('hex').slice(0, 16);
const packOf = (name) => {
  const bytes = packBytes([{ path: 'art/manifest.json', type: 'application/json', body: TEXT(JSON.stringify({ name })) }]);
  return { version: versionOf(bytes), bytes };
};
const OLD = packOf('old');
const NEW = packOf('new');
const nameOf = async (files) => (files ? (await (await files.fetch('art/manifest.json')).json()).name : null);

// `stored`: what the phone keeps; `answers`: one result (or Error) per download.
function setup({ stored = null, answers = [], keeps = true } = {}) {
  const calls = { get: [], put: [], downloads: 0 };
  return {
    calls,
    screen: () => ({ interrupted: async () => false, stop() {} }),
    cache: {
      async get(version) {
        calls.get.push(version);
        return stored && (version === null || version === stored.version) ? stored.bytes : null;
      },
      async put(version, bytes) { calls.put.push([version, bytes]); return keeps; },
    },
    download: async (onProgress) => {
      const a = answers[calls.downloads++];
      onProgress(1);
      if (a instanceof Error) throw a;
      return a;
    },
  };
}

test('the kept pack is used when its version fits', async () => {
  const s = setup({ stored: OLD });
  assert.equal(await nameOf(await getArt({ params: { a: OLD.version }, ...s })), 'old');
  assert.equal(s.calls.downloads, 0);
});

test('a new version is downloaded and kept', async () => {
  const progress = [];
  const s = setup({ stored: OLD, answers: [NEW] });
  assert.equal(await nameOf(await getArt({ params: { a: NEW.version }, ...s, onProgress: (f) => progress.push(f) })), 'new');
  assert.equal(s.calls.downloads, 1);
  assert.equal(s.calls.put.length, 1);
  assert.equal(s.calls.put[0][0], NEW.version);
  assert.deepEqual(progress, [0, 1]);
});

test('old art is not used when the new one cannot be downloaded', async () => {
  const s = setup({ stored: OLD, answers: [new Error('x'), new Error('x')] });
  assert.equal(await getArt({ params: { a: NEW.version }, ...s }), null);
  assert.equal(s.calls.downloads, 2);
});

test('a page opened without a code uses whatever is kept', async () => {
  const s = setup({ stored: OLD });
  assert.equal(await nameOf(await getArt({ params: null, ...s })), 'old');
  assert.deepEqual(s.calls.get, [null]);
  const none = setup();
  assert.equal(await getArt({ params: null, ...none }), null);
  assert.equal(none.calls.downloads, 0);
});

test('a game without art starts at once', async () => {
  const s = setup({ stored: OLD });
  assert.equal(await getArt({ params: { a: null }, ...s }), null);
  assert.equal(s.calls.downloads, 0);
  assert.deepEqual(s.calls.get, []);
});

test('one failed download is tried again', async () => {
  const s = setup({ answers: [new Error('wifi'), NEW] });
  assert.equal(await nameOf(await getArt({ params: { a: NEW.version }, ...s })), 'new');
  assert.equal(s.calls.downloads, 2);
});

test('a damaged download counts as failed, damaged kept art is downloaded again', async () => {
  const s = setup({
    stored: { version: NEW.version, bytes: new Uint8Array(9) },
    answers: [{ version: NEW.version, bytes: new Uint8Array(5) }, NEW],
  });
  assert.equal(await nameOf(await getArt({ params: { a: NEW.version }, ...s })), 'new');
  assert.equal(s.calls.put.length, 1);
});

test('a game that says it has no pack is not asked twice', async () => {
  const s = setup({ answers: [null] });
  assert.equal(await getArt({ params: { a: NEW.version }, ...s }), null);
  assert.equal(s.calls.downloads, 1);
});

test('full or hanging storage does not hold back the art', async () => {
  const s = setup({ answers: [NEW], keeps: false });
  assert.equal(await nameOf(await getArt({ params: { a: NEW.version }, ...s })), 'new');
  const slow = setup({ answers: [NEW] });
  slow.cache.put = () => new Promise(() => {});
  assert.equal(await nameOf(await getArt({ params: { a: NEW.version }, ...slow })), 'new');
});

test('art that is not what the code on the TV names is neither used nor kept', async () => {
  const renamed = { version: NEW.version, bytes: OLD.bytes }; // says it is NEW
  const s = setup({ answers: [renamed, OLD] });
  assert.equal(await getArt({ params: { a: NEW.version }, ...s }), null);
  assert.equal(s.calls.downloads, 2);
  assert.deepEqual(s.calls.put, []);
});

test('a game that cannot be reached is not tried twice', async () => {
  const s = setup({ answers: [Object.assign(new Error('no answer'), { unreachable: true }), NEW] });
  assert.equal(await getArt({ params: { a: NEW.version }, ...s }), null);
  assert.equal(s.calls.downloads, 1);
});

// A phone screen: `interruptions` says for each failure whether the phone was locked meanwhile.
function fakeScreen(interruptions = []) {
  const s = { started: 0, stopped: 0, asked: 0 };
  s.make = () => {
    s.started++;
    return { interrupted: async () => interruptions[s.asked++] === true, stop: () => { s.stopped++; } };
  };
  return s;
}

test('the screen is kept on during a download and only then', async () => {
  const kept = setup({ stored: OLD });
  const idle = fakeScreen();
  await getArt({ params: { a: OLD.version }, ...kept, screen: idle.make });
  assert.equal(idle.started, 0);
  for (const answers of [[NEW], [new Error('x'), new Error('x')], [null]]) {
    const s = setup({ answers });
    const screen = fakeScreen();
    await getArt({ params: { a: NEW.version }, ...s, screen: screen.make });
    assert.deepEqual([screen.started, screen.stopped], [1, 1]);
  }
});

test('a phone that was locked meanwhile gets another try', async () => {
  const gone = Object.assign(new Error('no answer'), { unreachable: true });
  const s = setup({ answers: [new Error('stalled'), new Error('stalled'), gone, NEW] });
  const screen = fakeScreen([true, true, true]);
  assert.equal(await nameOf(await getArt({ params: { a: NEW.version }, ...s, screen: screen.make })), 'new');
  assert.equal(s.calls.downloads, 4);
});

test('a phone that keeps being locked gets the plain look in the end', async () => {
  const s = setup({ answers: Array(20).fill(new Error('stalled')) });
  const screen = fakeScreen(Array(20).fill(true));
  assert.equal(await getArt({ params: { a: NEW.version }, ...s, screen: screen.make }), null);
  assert.equal(s.calls.downloads, 5);
});

test('watchScreen waits for a hidden page and tells about it once', async () => {
  const listeners = new Set();
  const doc = {
    visibilityState: 'visible',
    addEventListener: (k, fn) => listeners.add(fn),
    removeEventListener: (k, fn) => listeners.delete(fn),
  };
  const show = (v) => { doc.visibilityState = v; for (const fn of [...listeners]) fn(); };
  let stopped = 0;
  const w = watchScreen({ keepAwake: () => ({ stop: () => { stopped++; } }), doc });
  assert.equal(await w.interrupted(), false);
  show('hidden');
  let answer = null;
  w.interrupted().then((v) => { answer = v; });
  await flush();
  assert.equal(answer, null); // still in the pocket: no point in trying
  show('visible');
  await flush();
  assert.equal(answer, true);
  assert.equal(await w.interrupted(), false);
  w.stop();
  assert.equal(stopped, 1);
  assert.equal(listeners.size, 0);
});
