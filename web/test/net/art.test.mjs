import test from 'node:test';
import assert from 'node:assert/strict';
import { downloadArt } from '../../js/net/art.js';
import { createFakeTransportFactory } from './fake-transport.mjs';
import { LINK_TIMING } from '../../js/net/link.js';
import { createFakeClock, flush } from '../../js/util/clock.js';

const PARAMS = { h: '10.0.0.1', p: 1, u: 'u', w: 'w', f: 'f', t: 'tok', a: '0123456789abcdef' };
const VERSION = '0123456789abcdef';

function start(opts = {}) {
  const factory = createFakeTransportFactory({ autoOpen: opts.autoOpen !== false });
  const clock = createFakeClock();
  const progress = [];
  const result = downloadArt(PARAMS, { transportFactory: factory, clock, onProgress: (f) => progress.push(f), ...opts });
  const out = { value: undefined, error: null };
  const settled = result.then((v) => { out.value = v; }, (e) => { out.error = e; });
  return { t: factory.last(), factory, clock, progress, out, settled };
}

test('downloads the pack and reports the progress', async () => {
  const d = start();
  await flush();
  assert.deepEqual(d.t.sent, ['{"t":"art","token":"tok"}']);
  d.t.recvText({ t: 'art', size: 5, version: VERSION });
  d.t.recvBinary(new Uint8Array([1, 2]));
  d.t.recvBinary(new Uint8Array([3, 4, 5]));
  await d.settled;
  assert.equal(d.out.error, null);
  assert.equal(d.out.value.version, VERSION);
  assert.deepEqual([...d.out.value.bytes], [1, 2, 3, 4, 5]);
  assert.deepEqual(d.progress, [0, 0.4, 1]);
  assert.equal(d.t.closed, true);
  assert.equal(d.clock.pending(), 0);
});

test('a game without a pack gives null', async () => {
  const d = start();
  await flush();
  d.t.recvText({ t: 'none' });
  await d.settled;
  assert.equal(d.out.error, null);
  assert.equal(d.out.value, null);
  assert.equal(d.t.closed, true);
});

test('broken answers are errors and close the connection', async () => {
  const header = { t: 'art', size: 3, version: VERSION };
  const cases = {
    'more bytes than promised': (t) => { t.recvText(header); t.recvBinary(new Uint8Array(4)); },
    'fewer bytes than promised': (t) => { t.recvText(header); t.recvBinary(new Uint8Array(2)); t.remoteClose(); },
    'closed before the answer': (t) => t.remoteClose(),
    'bytes before the header': (t) => t.recvBinary(new Uint8Array(1)),
    'a second header': (t) => { t.recvText(header); t.recvText(header); },
    'not JSON': (t) => t.recvText('nonsense'),
    'an unknown answer': (t) => t.recvText({ t: 'joined' }),
    'a bad version': (t) => t.recvText({ ...header, version: '../x' }),
    'no size': (t) => t.recvText({ t: 'art', version: VERSION }),
    'a huge size': (t) => t.recvText({ ...header, size: 1e12 }),
  };
  for (const [what, act] of Object.entries(cases)) {
    const d = start();
    await flush();
    act(d.t);
    await d.settled;
    assert.ok(d.out.error instanceof Error, what);
    assert.equal(d.t.closed, true, what);
    assert.equal(d.clock.pending(), 0, what);
  }
});

test('pings are ignored', async () => {
  const d = start();
  await flush();
  d.t.recvText({ t: 'ping' });
  d.t.recvText({ t: 'art', size: 1, version: VERSION });
  d.t.recvText({ t: 'ping' });
  d.t.recvBinary(new Uint8Array([9]));
  await d.settled;
  assert.deepEqual([...d.out.value.bytes], [9]);
});

test('silence ends the download, slow bytes do not', async () => {
  const d = start({ stallMs: 1000 });
  await flush();
  d.t.recvText({ t: 'art', size: 10, version: VERSION });
  for (let i = 0; i < 5; i++) {
    await d.clock.advanceAsync(900);
    d.t.recvBinary(new Uint8Array(1));
  }
  assert.equal(d.out.error, null);
  await d.clock.advanceAsync(1001);
  await d.settled;
  assert.match(d.out.error.message, /stopped/);
  assert.equal(d.t.closed, true);
});

test('the connection gets as much time as the one of the game itself', async () => {
  const d = start({ autoOpen: false });
  await d.clock.advanceAsync(LINK_TIMING.openTimeout - 1);
  assert.equal(d.out.error, null);
  await d.clock.advanceAsync(2);
  await d.settled;
  assert.equal(d.out.error.unreachable, true);
  assert.equal(d.t.closed, true);

  const failed = start({ autoOpen: false });
  failed.t.fail(new Error('ice failed'));
  await failed.settled;
  assert.match(failed.out.error.message, /ice failed/);
  assert.equal(failed.out.error.unreachable, true);
  assert.equal(failed.t.closed, true);
  assert.equal(failed.clock.pending(), 0);
});

test('a connection lost later is not "unreachable"', async () => {
  const d = start();
  await flush();
  d.t.remoteClose();
  await d.settled;
  assert.ok(!d.out.error.unreachable);
});

test('a transport that cannot be made is an error', async () => {
  await assert.rejects(downloadArt(PARAMS, { transportFactory: () => { throw new Error('no WebRTC'); }, clock: createFakeClock() }), /no WebRTC/);
});
