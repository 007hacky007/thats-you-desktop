// The public page has no game art of its own. Before the game screens start it gets the art pack
// the game sends over Wi-Fi, or the copy the phone kept from last time.

import { parsePack, createPackFiles } from './assets/pack.js';
import { keepAwake as keepScreenOn } from './ui/wakelock.js';

const ATTEMPTS = 2;
const MAX_DOWNLOADS = 5; // with the ones a locked phone interrupted

// Keeps the screen on during a download: a locked phone stops the page. Not every browser allows
// that before the first tap, so it also notices when the page was hidden.
export function watchScreen({ keepAwake = keepScreenOn, doc = globalThis.document } = {}) {
  const awake = keepAwake();
  let wasHidden = doc.visibilityState === 'hidden';
  let onVisible = null;
  const onChange = () => {
    if (doc.visibilityState === 'hidden') wasHidden = true;
    else if (onVisible) onVisible();
  };
  doc.addEventListener('visibilitychange', onChange);
  return {
    // Was the page hidden since the last call? Answers when it is visible (again).
    async interrupted() {
      if (doc.visibilityState === 'hidden') await new Promise((resolve) => { onVisible = resolve; });
      onVisible = null;
      const was = wasHidden;
      wasHidden = false;
      return was;
    },
    stop() {
      doc.removeEventListener('visibilitychange', onChange);
      awake.stop();
    },
  };
}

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
export async function getArt({ params, cache, download, onProgress = () => {}, screen = watchScreen, log = null }) {
  if (!params) return open(await cache.get(null));
  if (!params.a) return null;
  const kept = open(await cache.get(params.a));
  if (kept) return kept;
  const watch = screen();
  try {
    let failed = 0;
    for (let i = 0; i < MAX_DOWNLOADS && failed < ATTEMPTS; i++) {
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
        if (await watch.interrupted()) continue;
        if (e && e.unreachable) return null; // that try was already a patient one
        failed++;
      }
    }
    return null;
  } finally {
    watch.stop();
  }
}
