import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createPackCache, CACHE_NAME } from '../../js/assets/pack-cache.js';

// Cache Storage as far as the art cache uses it.
export function fakeCaches({ full = false } = {}) {
  const stores = new Map();
  const abs = (r) => new URL(typeof r === 'string' ? r : r.url, 'https://page.invalid/p1/').href;
  return {
    stores,
    async open(name) {
      if (!stores.has(name)) stores.set(name, new Map());
      const m = stores.get(name);
      return {
        async put(req, res) {
          if (full) throw new DOMException('no room', 'QuotaExceededError');
          m.set(abs(req), new Uint8Array(await res.arrayBuffer()));
        },
        async match(req) { return m.has(abs(req)) ? new Response(m.get(abs(req))) : undefined; },
        async keys() { return [...m.keys()].map((url) => ({ url })); },
        async delete(req) { return m.delete(abs(req)); },
      };
    },
  };
}

const V1 = '0123456789abcdef';
const V2 = 'fedcba9876543210';

test('a stored pack comes back by its version', async () => {
  const cache = createPackCache({ caches: fakeCaches() });
  assert.equal(await cache.get(V1), null);
  assert.equal(await cache.put(V1, new Uint8Array([1, 2])), true);
  assert.deepEqual([...await cache.get(V1)], [1, 2]);
  assert.equal(await cache.get(V2), null);
});

test('only the newest pack is kept, and get(null) returns it', async () => {
  const caches = fakeCaches();
  const cache = createPackCache({ caches });
  assert.equal(await cache.get(null), null);
  await cache.put(V1, new Uint8Array([1]));
  await cache.put(V2, new Uint8Array([2]));
  assert.equal(await cache.get(V1), null);
  assert.deepEqual([...await cache.get(null)], [2]);
  assert.equal(caches.stores.get(CACHE_NAME).size, 1);
});

test('blocked or full storage is no error', async () => {
  const throwing = { open: async () => { throw new DOMException('blocked', 'SecurityError'); } };
  for (const caches of [undefined, null, throwing]) {
    const cache = createPackCache({ caches });
    assert.equal(await cache.get(V1), null);
    assert.equal(await cache.get(null), null);
    assert.equal(await cache.put(V1, new Uint8Array([1])), false);
  }
  assert.equal(await createPackCache({ caches: fakeCaches({ full: true }) }).put(V1, new Uint8Array([1])), false);
});

test('the service worker does not delete the art', () => {
  const sw = readFileSync(new URL('../../sw.js', import.meta.url), 'utf8');
  const prefix = /CACHE_PREFIX = '([^']+)'/.exec(sw)[1];
  assert.equal(CACHE_NAME.startsWith(prefix), false);
});
