// The art pack the game sends to the public page (made by pipeline/art_pack.py):
// "IWYKART1", header length (uint32, little endian), JSON header
// { files: [{ path, type, size }] }, then all file bodies back to back.

import { isSafePath } from './assets.js';

const MAGIC = 'IWYKART1';
const HEAD = MAGIC.length + 4;

// -> { files: Map(path -> { type, bytes }) } or null when anything is wrong.
export function parsePack(bytes) {
  if (!(bytes instanceof Uint8Array) || bytes.length < HEAD) return null;
  for (let i = 0; i < MAGIC.length; i++) if (bytes[i] !== MAGIC.charCodeAt(i)) return null;
  const length = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength).getUint32(MAGIC.length, true);
  let at = HEAD + length;
  if (at > bytes.length) return null;
  let list;
  try {
    list = JSON.parse(new TextDecoder().decode(bytes.subarray(HEAD, at))).files;
  } catch {
    return null;
  }
  if (!Array.isArray(list)) return null;
  const files = new Map();
  for (const f of list) {
    if (!f || !isSafePath(f.path) || typeof f.type !== 'string') return null;
    if (!Number.isSafeInteger(f.size) || f.size < 0 || at + f.size > bytes.length) return null;
    files.set(f.path, { type: f.type, bytes: bytes.subarray(at, at + f.size) });
    at += f.size;
  }
  return at === bytes.length ? { files } : null;
}

function blobUrl(bytes, type) {
  return URL.createObjectURL(new Blob([bytes], { type }));
}

// The files of a pack for code that otherwise loads them from the web server.
export function createPackFiles(pack, { makeUrl = blobUrl } = {}) {
  const urls = new Map();
  return {
    async fetch(path) {
      const f = pack.files.get(path);
      if (!f) return new Response(null, { status: 404 });
      return new Response(f.bytes, { headers: { 'Content-Type': f.type } });
    },
    url(path) {
      const f = pack.files.get(path);
      if (!f) return null;
      if (!urls.has(path)) urls.set(path, makeUrl(f.bytes, f.type));
      return urls.get(path);
    },
  };
}
