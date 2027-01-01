import test from 'node:test';
import assert from 'node:assert/strict';
import { watchPeer, failureLines, describePhone, reportText } from '../../js/net/diagnose.js';

const PARAMS = { h: '192.168.1.20', p: 47000, u: 'ufrag123', w: 'password456', f: 'fingerprint789', t: 'token000' };

function fakePc(stats) {
  return {
    iceConnectionState: 'checking', connectionState: 'connecting', iceGatheringState: 'complete',
    async getStats() { return new Map(stats.map((s, i) => [String(i), s])); },
  };
}

test('watchPeer sums the candidate pairs and keeps the steps with their times', async () => {
  let now = 1000;
  const pc = fakePc([
    { type: 'candidate-pair', requestsSent: 20, responsesReceived: 0, state: 'in-progress' },
    { type: 'candidate-pair', requestsSent: 4, responsesReceived: 1, state: 'failed' },
    { type: 'local-candidate', candidateType: 'host', protocol: 'udp', networkType: 'wifi', address: '10.1.2.3' },
    { type: 'remote-candidate', candidateType: 'host' },
  ]);
  const w = watchPeer(pc, { now: () => now });
  now = 1100;
  w.step('offer');
  now = 1250;
  w.step('ice checking');
  w.step('ice checking');
  await w.poll();
  const i = w.info();
  assert.deepEqual(i.steps, ['offer 0.1', 'ice checking 0.3']);
  assert.equal(i.sent, 24);
  assert.equal(i.answered, 1);
  assert.deepEqual(i.local, ['host udp wifi']);
  assert.ok(!JSON.stringify(i).includes('10.1.2.3'), "the phone's own address stays out");
});

test('watchPeer survives a browser without getStats and one that fails', async () => {
  const bare = watchPeer({}, { now: () => 0 });
  await bare.poll();
  assert.equal(bare.info().sent, null);
  const broken = watchPeer({ async getStats() { throw new Error('no'); } }, { now: () => 0 });
  await broken.poll();
  assert.equal(broken.info().sent, null);
});

test('failureLines name the address, the cause and the counters, unknown when missing', () => {
  const base = { params: PARAMS, mode: 'first', cause: 'open-timeout', reason: undefined, ms: 17000 };
  const full = failureLines({ ...base, info: { ice: 'checking', dtls: 'connecting', gathering: 'complete', steps: ['offer 0.1'], local: ['host udp wifi'], sent: 24, answered: 0 } }).join('\n');
  assert.match(full, /192\.168\.1\.20:47000/);
  assert.match(full, /open-timeout after 17\.0 s/);
  assert.match(full, /24 sent, 0 answered/);
  assert.match(full, /host udp wifi/);
  const bare = failureLines({ ...base, info: null }).join('\n');
  assert.match(bare, /unknown/);
  for (const secret of [PARAMS.u, PARAMS.w, PARAMS.f, PARAMS.t]) assert.ok(!full.includes(secret));
});

test('describePhone uses client hints, Brave, the network and the permissions', async () => {
  const nav = {
    userAgent: 'Mozilla/5.0 (Linux; Android 10; K) Chrome/159.0.0.0 Mobile Safari/537.36',
    onLine: true,
    connection: { type: 'wifi' },
    brave: { isBrave: async () => true },
    userAgentData: {
      getHighEntropyValues: async () => ({
        platform: 'Android', platformVersion: '17.0.0', model: 'SM-S938U',
        fullVersionList: [{ brand: 'Not.A/Brand', version: '8' }, { brand: 'Chromium', version: '159.0.8154.113' }, { brand: 'Brave', version: '159.0.8154.113' }],
      }),
    },
    permissions: {
      query: async ({ name }) => {
        if (name === 'local-network') return { state: 'prompt' };
        throw new TypeError('unknown name');
      },
    },
  };
  const text = (await describePhone(nav)).join('\n');
  assert.match(text, /Brave 159\.0\.8154\.113/);
  assert.match(text, /Android 17\.0\.0/);
  assert.match(text, /SM-S938U/);
  assert.match(text, /network wifi/);
  assert.match(text, /local-network prompt/);
});

test('describePhone falls back to the user agent and never throws or hangs', async () => {
  const text = (await describePhone({ userAgent: 'UA iPhone', onLine: false })).join('\n');
  assert.match(text, /UA iPhone/);
  assert.match(text, /offline/);
  const stuck = { userAgent: 'UA stuck', userAgentData: { getHighEntropyValues: () => new Promise(() => {}) }, permissions: { query: () => new Promise(() => {}) } };
  assert.match((await describePhone(stuck, 20)).join('\n'), /UA stuck/);
});

test('reportText adds the log and blanks the secrets of the QR code', () => {
  const entries = [
    { t: 0, level: 'warn', msg: 'bad sdp a=ice-pwd:password456 ufrag123 token000 fingerprint789' },
    { t: 1500, level: 'info', msg: 'link end: open-timeout' },
  ];
  const text = reportText(['line one'], entries, PARAMS);
  assert.match(text, /^line one/);
  assert.match(text, /link end: open-timeout/);
  for (const secret of [PARAMS.u, PARAMS.w, PARAMS.f, PARAMS.t]) assert.ok(!text.includes(secret), secret);
  assert.equal(reportText(['a'], Array.from({ length: 200 }, (_, i) => ({ t: i, level: 'info', msg: 'm' + i })), PARAMS).split('\n').filter((l) => / m\d+$/.test(l)).length, 60);
});
