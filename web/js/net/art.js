// Downloads the art pack from the game over a short data channel connection of its own, before
// the game's own connection starts (native/iwyknet/server/art.go is the other side).

import { LINK_TIMING } from './link.js';

const VERSION = /^[0-9a-f]{16}$/;
const MAX_SIZE = 64 << 20;

// -> Promise<{ version, bytes } | null>; null when the game has no pack. Rejects when the game cannot
// be reached within openMs (error.unreachable), sends something unexpected, or sends nothing for stallMs.
export function downloadArt(params, {
  transportFactory, clock, onProgress = () => {}, openMs = LINK_TIMING.openTimeout, stallMs = 20000,
}) {
  return new Promise((resolve, reject) => {
    let transport = null;
    let timer = null;
    let settled = false;
    let version = null;
    let bytes = null;
    let got = 0;
    let opened = false;

    function finish(error, value) {
      if (settled) return;
      settled = true;
      clock.clearTimeout(timer);
      if (transport) transport.close();
      if (error) reject(opened ? error : Object.assign(error, { unreachable: true }));
      else resolve(value);
    }
    const fail = (why) => finish(new Error(`art download: ${why}`));

    function expect(ms, why) {
      if (settled) return;
      clock.clearTimeout(timer);
      timer = clock.setTimeout(() => fail(why), ms);
    }

    function onText(text) {
      if (settled) return;
      let m;
      try {
        m = JSON.parse(text);
      } catch {
        fail('bad answer');
        return;
      }
      if (m && m.t === 'ping') return;
      if (m && m.t === 'none' && !bytes) {
        finish(null, null);
        return;
      }
      if (!m || m.t !== 'art' || bytes || !VERSION.test(m.version)
        || !Number.isSafeInteger(m.size) || m.size < 1 || m.size > MAX_SIZE) {
        fail('unexpected answer');
        return;
      }
      version = m.version;
      bytes = new Uint8Array(m.size);
      expect(stallMs, 'the game stopped sending');
      onProgress(0);
    }

    function onBinary(chunk) {
      if (settled) return;
      if (!bytes || got + chunk.length > bytes.length) {
        fail('unexpected data');
        return;
      }
      bytes.set(chunk, got);
      got += chunk.length;
      expect(stallMs, 'the game stopped sending');
      onProgress(got / bytes.length);
      if (got === bytes.length) finish(null, { version, bytes });
    }

    try {
      transport = transportFactory(params);
    } catch (e) {
      finish(e);
      return;
    }
    transport.onText = onText;
    transport.onBinary = onBinary;
    transport.onClose = () => fail('connection lost');
    expect(openMs, 'the game does not answer');
    transport.open().then(() => {
      if (settled) return;
      opened = true;
      expect(stallMs, 'the game stopped sending');
      if (!transport.sendText(JSON.stringify({ t: 'art', token: params.t }))) fail('connection lost');
    }, finish);
  });
}
