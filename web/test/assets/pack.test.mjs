import test from 'node:test';
import assert from 'node:assert/strict';
import { parsePack, createPackFiles } from '../../js/assets/pack.js';
import { packBytes, TWO_FILES, TEXT } from './pack-fixture.mjs';

test('a pack gives back its files', () => {
  const pack = parsePack(packBytes(TWO_FILES));
  assert.deepEqual([...pack.files.keys()], ['art/manifest.json', 'art/ui/a.webp']);
  assert.equal(pack.files.get('art/ui/a.webp').type, 'image/webp');
  assert.deepEqual([...pack.files.get('art/ui/a.webp').bytes], [1, 2, 3]);
});

test('a pack inside a bigger buffer is read from its own start', () => {
  const plain = packBytes(TWO_FILES);
  const big = new Uint8Array(plain.length + 7);
  big.set(plain, 7);
  assert.deepEqual([...parsePack(big.subarray(7)).files.get('art/ui/a.webp').bytes], [1, 2, 3]);
});

test('damaged packs are refused', () => {
  const [a, b] = TWO_FILES;
  const bad = {
    'wrong magic': packBytes(TWO_FILES, { magic: 'IWYKART2' }),
    'header longer than the data': packBytes(TWO_FILES, { headerLength: 100000 }),
    'cut header': packBytes(TWO_FILES, { headerLength: 5 }),
    'a file too short': packBytes([a, { ...b, size: 4 }]),
    'bytes left over': packBytes(TWO_FILES, { tail: new Uint8Array(1) }),
    'negative size': packBytes([{ ...a, size: -1 }, b]),
    'a size that is not a number': packBytes([{ ...a, size: '12' }, b]),
    'a path out of the pack': packBytes([a, { ...b, path: 'art/../../x.webp' }]),
    'an absolute path': packBytes([a, { ...b, path: '/x.webp' }]),
    empty: new Uint8Array(0),
    'only the magic': TEXT('IWYKART1'),
  };
  for (const [what, bytes] of Object.entries(bad)) assert.equal(parsePack(bytes), null, what);
  assert.equal(parsePack(null), null);
});

test('files are served like a web server would', async () => {
  const files = createPackFiles(parsePack(packBytes(TWO_FILES)), { makeUrl: () => 'blob:x' });
  const res = await files.fetch('art/manifest.json');
  assert.equal(res.ok, true);
  assert.equal(res.headers.get('content-type'), 'application/json');
  assert.deepEqual(await res.json(), { schema: 1 });
  const missing = await files.fetch('art/none.png');
  assert.equal(missing.status, 404);
  assert.equal(missing.ok, false);
});

test('every file gets one address, made when it is first needed', () => {
  const made = [];
  const files = createPackFiles(parsePack(packBytes(TWO_FILES)), {
    makeUrl: (bytes, type) => { made.push(type); return `blob:${made.length}`; },
  });
  assert.deepEqual(made, []);
  assert.equal(files.url('art/ui/a.webp'), 'blob:1');
  assert.equal(files.url('art/ui/a.webp'), 'blob:1');
  assert.deepEqual(made, ['image/webp']);
  assert.equal(files.url('art/none.png'), null);
});

test('the default address is a blob with the right type', async () => {
  const files = createPackFiles(parsePack(packBytes(TWO_FILES)));
  const res = await fetch(files.url('art/ui/a.webp'));
  assert.equal(res.headers.get('content-type'), 'image/webp');
  assert.deepEqual([...new Uint8Array(await res.arrayBuffer())], [1, 2, 3]);
});
