// Keeps the newest art pack on the phone, so the next start needs no download.
// Storage that is blocked (private window) or full only means "nothing kept".

// Not "iwyk-...": the service worker deletes every cache with that prefix.
export const CACHE_NAME = 'thatsyou-art';

const keyOf = (version) => `art-pack/${version}`;

export function createPackCache({ caches = globalThis.caches } = {}) {
  return {
    // The pack of `version`, or whichever is stored for null.
    async get(version) {
      try {
        const cache = await caches.open(CACHE_NAME);
        const key = version === null ? (await cache.keys())[0] : keyOf(version);
        const res = key ? await cache.match(key) : null;
        return res ? new Uint8Array(await res.arrayBuffer()) : null;
      } catch {
        return null;
      }
    },
    async put(version, bytes) {
      try {
        const cache = await caches.open(CACHE_NAME);
        // the old pack goes first: the phone may not have room for two
        for (const key of await cache.keys()) await cache.delete(key);
        await cache.put(keyOf(version), new Response(bytes));
        return true;
      } catch {
        return false;
      }
    },
  };
}
