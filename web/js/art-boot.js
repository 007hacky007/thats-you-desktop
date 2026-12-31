// The public page has no game art of its own. Before the game screens start it gets the art pack
// the game sends over Wi-Fi, or the copy the phone kept from last time.

import { parsePack, createPackFiles } from './assets/pack.js';

const ATTEMPTS = 2;

function open(bytes) {
  const pack = bytes ? parsePack(bytes) : null;
  return pack ? createPackFiles(pack) : null;
}

// True when `got` is the pack the QR code names: only that may be shown and kept under its version.
// Without crypto.subtle (plain http, development) there is no Cache Storage either.
async function isPackOf(version, got) {
  if (got.version !== version) return false;
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) return true;
  const hash = new Uint8Array(await subtle.digest('SHA-256', got.bytes));
  return Array.from(hash.subarray(0, 8), (b) => b.toString(16).padStart(2, '0')).join('') === version;
}

// params: the join params, or null for a page opened without a code. download(onProgress) resolves
// to { version, bytes } or null. -> the files of the pack (see createPackFiles) or null: plain look.
export async function getArt({ params, cache, download, onProgress = () => {}, log = null }) {
  if (!params) return open(await cache.get(null));
  if (!params.a) return null;
  const kept = open(await cache.get(params.a));
  if (kept) return kept;
  for (let i = 0; i < ATTEMPTS; i++) {
    onProgress(0);
    try {
      const got = await download(onProgress);
      if (!got) return null;
      const files = (await isPackOf(params.a, got)) ? open(got.bytes) : null;
      if (!files) throw new Error('damaged art pack');
      Promise.resolve(cache.put(got.version, got.bytes)).catch(() => {}); // storage never holds back the page
      return files;
    } catch (e) {
      log?.warn?.(`${e && e.message}`);
      if (e && e.unreachable) return null; // the first try was already a patient one
    }
  }
  return null;
}
