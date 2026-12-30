// Loads the real control plane into the browser: Code.gs and the other .gs files
// of the Apps Script project, and the very hack/*.js harness that runs them in
// Node (sheet-mock.js, gas-fakes.js, formula-port.js). Those files are CommonJS
// and expect fs, path, crypto and Buffer; this file gives them just enough of
// each. Nothing is rewritten: tools/build-web.sh copies the files as they are.
(function () {
  'use strict';
  const GS = ['Code.gs', 'Runtime.gs', 'Selftest.gs', 'Sheetstor.gs'];
  const JS = ['sheet-mock.js', 'gas-fakes.js', 'formula-port.js'];
  const text = {};

  // ---- Buffer: the handful of conversions gas-fakes.js needs ----
  class Buf extends Uint8Array {
    static from(data, enc) {
      if (typeof data === 'string') {
        if (enc === 'base64') return new Buf(Array.from(atob(data), ch => ch.charCodeAt(0)));
        return new Buf(new TextEncoder().encode(data));
      }
      return new Buf(Array.from(data));
    }
    toString(enc) {
      if (enc === 'base64') { let s = ''; this.forEach(b => { s += String.fromCharCode(b); }); return btoa(s); }
      return new TextDecoder().decode(this);
    }
  }

  // ---- crypto.createHash('sha256'): synchronous, as Utilities.computeDigest is ----
  function sha256(bytes) {
    const K = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
      0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
      0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
      0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
      0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
      0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
      0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
      0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];
    const H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const len = bytes.length;
    const padded = new Uint8Array(((len + 9 + 63) >> 6) << 6);
    padded.set(bytes); padded[len] = 0x80;
    const view = new DataView(padded.buffer);
    view.setUint32(padded.length - 4, len * 8); view.setUint32(padded.length - 8, Math.floor(len / 0x20000000));
    const w = new Uint32Array(64);
    const rot = (x, n) => (x >>> n) | (x << (32 - n));
    for (let o = 0; o < padded.length; o += 64) {
      for (let i = 0; i < 16; i++) w[i] = view.getUint32(o + i * 4);
      for (let i = 16; i < 64; i++) {
        const s0 = rot(w[i - 15], 7) ^ rot(w[i - 15], 18) ^ (w[i - 15] >>> 3);
        const s1 = rot(w[i - 2], 17) ^ rot(w[i - 2], 19) ^ (w[i - 2] >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
      }
      let [a, b, c, d, e, f, g, h] = H;
      for (let i = 0; i < 64; i++) {
        const t1 = (h + (rot(e, 6) ^ rot(e, 11) ^ rot(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
        const t2 = ((rot(a, 2) ^ rot(a, 13) ^ rot(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
        h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      [a, b, c, d, e, f, g, h].forEach((v, i) => { H[i] = (H[i] + v) | 0; });
    }
    const out = new Buf(32);
    H.forEach((v, i) => { out[i * 4] = v >>> 24; out[i * 4 + 1] = (v >>> 16) & 255; out[i * 4 + 2] = (v >>> 8) & 255; out[i * 4 + 3] = v & 255; });
    return out;
  }
  const crypto = { createHash: () => { let data = new Uint8Array(0); const h = {
    update(b) { const add = typeof b === 'string' ? new TextEncoder().encode(b) : Uint8Array.from(b);
      const n = new Uint8Array(data.length + add.length); n.set(data); n.set(add, data.length); data = n; return h; },
    digest: () => sha256(data) }; return h; } };

  const base = (p) => String(p).split('/').pop();
  const fs = {
    readFileSync: (p) => { const k = base(p); if (!(k in text)) throw new Error('ENOENT: ' + p); return text[k]; },
    readdirSync: () => GS.slice(),
  };
  const path = { join: (...parts) => parts.join('/'), basename: base, dirname: (p) => String(p).split('/').slice(0, -1).join('/') || '.' };

  const cache = {};
  function req(name) {
    if (name === 'fs') return fs;
    if (name === 'path') return path;
    if (name === 'crypto') return crypto;
    const key = base(name).replace(/\.js$/, '') + '.js';
    if (cache[key]) return cache[key].exports;
    if (!(key in text)) throw new Error('cannot load ' + name);
    const module = { exports: {} };
    cache[key] = module;
    // `process.env` is how the harness reads SHEET_LOCALE; the browser runs en_US
    new Function('require', 'module', 'exports', '__dirname', 'Buffer', 'process', text[key])(req, module, module.exports, 'src/hack', Buf, { env: {} });
    return module.exports;
  }

  // Fetches the sources once and resolves to loadControlPlane from hack/sheet-mock.js.
  window.loadSheeternetes = async function (root) {
    await Promise.all(GS.map(f => fetch(root + f).then(r => { if (!r.ok) throw new Error(f + ': HTTP ' + r.status); return r.text(); }).then(t => { text[f] = t; })));
    await Promise.all(JS.map(f => fetch(root + 'hack/' + f).then(r => { if (!r.ok) throw new Error(f + ': HTTP ' + r.status); return r.text(); }).then(t => { text[f] = t; })));
    return req('sheet-mock.js').loadControlPlane;
  };
  window.__sha256 = (s) => Array.from(sha256(new TextEncoder().encode(s)), b => b.toString(16).padStart(2, '0')).join('');
}());
