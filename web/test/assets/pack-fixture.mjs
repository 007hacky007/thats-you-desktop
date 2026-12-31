// Builds art packs for tests, in the layout of pipeline/art_pack.py.

export const TEXT = (s) => new TextEncoder().encode(s);

export function packBytes(files, { magic = 'IWYKART1', headerLength = null, tail = null } = {}) {
  const header = TEXT(JSON.stringify({ files: files.map((f) => ({ path: f.path, type: f.type, size: f.size ?? f.body.length })) }));
  const parts = [TEXT(magic), new Uint8Array(4), header, ...files.map((f) => f.body)];
  if (tail) parts.push(tail);
  new DataView(parts[1].buffer).setUint32(0, headerLength ?? header.length, true);
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) {
    out.set(p, at);
    at += p.length;
  }
  return out;
}

export const TWO_FILES = [
  { path: 'art/manifest.json', type: 'application/json', body: TEXT('{"schema":1}') },
  { path: 'art/ui/a.webp', type: 'image/webp', body: new Uint8Array([1, 2, 3]) },
];
