#!/usr/bin/env node
// Local drop-in for the Apps Script apiserver — runs the REAL Code.gs control
// plane (reconcile + scheduler + controllers) with an in-memory store instead
// of a Google Sheet. Lets you test the kubelet + Docker path end-to-end without
// deploying anything to Google. Point kubelets at http://localhost:8787/exec.
//
//   node hack/local-apiserver.js
//
// This is a TEST HARNESS. The real control plane is Code.gs running in Apps
// Script on top of an actual spreadsheet. Same code, different datastore.
const http = require('http');
const { loadControlPlane } = require('./sheet-mock');

// SCHEDULER=script switches to the Apps Script scheduler; default is the formula
// (evaluated locally by hack/formula-port.js, see hack/sheet-mock.js).
// TOKEN replaces the one written in Code.gs: in a shared cluster the default
// token would let any pod drive this control plane.
const api = loadControlPlane({ scheduler: process.env.SCHEDULER, token: process.env.TOKEN });
if (process.env.NO_SAMPLES) api.ensureTabs();
else api.setup();  // seed tabs + sample deployments (nginx x3, redis x1)
api._saveRevision();

const PORT = process.env.PORT || 8787;
http.createServer((req, res) => {
  const u = new URL(req.url, 'http://localhost');
  const send = (out) => { res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(out); };
  if (req.method === 'GET') {
    const e = { parameter: Object.fromEntries(u.searchParams) };
    send(api.doGet(e)._t);
  } else {
    let b = ''; req.on('data', c => b += c);
    // Google Sheets records every edit in the file's version history; emulate it
    req.on('end', () => { try { const out = api.doPost({ postData: { contents: b } })._t; api._saveRevision(); send(out); }
      catch (err) { res.writeHead(500); res.end(JSON.stringify({ error: String(err) })); } });
  }
}).listen(PORT, process.env.HOST || '0.0.0.0', () => console.log(`[local-apiserver] Code.gs control plane on http://localhost:${PORT}/exec`));
