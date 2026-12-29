#!/usr/bin/env node
// kubelet.sh with an unreliable control plane: it may only remove containers on a
// valid answer that lists the pods of the node. Needs bash, curl and jq, not Docker
// (hack/fake-docker.sh stands in for it).
//
//   node hack/test-kubelet.js          KUBELET=path/to/kubelet.sh to test another one
'use strict';
const { spawn } = require('child_process');
const fs = require('fs');
const http = require('http');
const os = require('os');
const path = require('path');

let pass = 0, fail = 0;
const check = (n, c, d) => { if (c) { pass++; console.log('  PASS', n); } else { fail++; console.log('  FAIL', n, '->', JSON.stringify(d)); } };
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function until(cond, ms = 15000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) if (cond()) return true;
  return false;
}

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'sk-kubelet-'));
const bin = path.join(tmp, 'bin'), containers = path.join(tmp, 'containers');
fs.mkdirSync(bin); fs.mkdirSync(containers);
fs.symlinkSync(path.join(__dirname, 'fake-docker.sh'), path.join(bin, 'docker'));
const running = () => fs.readdirSync(containers).sort().join(' ');

const pod = name => ({ name, deployment: 'web', image: 'nginx', command: '', cpu_req: 100, mem_req: 64, desired: 'Running' });
const list = (...names) => ({ status: 200, body: JSON.stringify({ pods: names.map(pod) }) });

let answer = list('web-1', 'web-2'), beats = 0;
const server = http.createServer((req, res) => {
  req.resume().on('end', () => {
    beats++;
    if (answer.drop) return req.socket.destroy();
    res.writeHead(answer.status, { 'Content-Type': answer.type || 'application/json' });
    res.end(answer.body);
  });
});

(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const kubelet = spawn('bash', [process.env.KUBELET || path.join(__dirname, '..', 'kubelet.sh')], {
    env: { ...process.env, PATH: bin + path.delimiter + process.env.PATH, FAKE_DOCKER_DIR: containers,
      WEBAPP_URL: `http://127.0.0.1:${server.address().port}/exec`, TOKEN: 't', NODE_NAME: 'node-a', NODE_IP: '127.0.0.1',
      INTERVAL: '0.1', LOG_TAIL: '0', REPORT_STATS: '0' },
  });
  let log = '', alive = true;
  kubelet.stdout.on('data', d => { log += d; });
  kubelet.stderr.on('data', d => { log += d; });
  kubelet.on('exit', () => { alive = false; });
  // a full tick on the current answer: the third request starts after the second was handled
  const ticks = async () => { const from = beats; await until(() => beats >= from + 3 || !alive); };

  console.log('\n== the control plane answers ==');
  check('both pods start', await until(() => running() === 'sk_web-1 sk_web-2'), running());

  console.log('\n== the control plane does not answer properly ==');
  const broken = {
    'connection dropped': { drop: true },
    'HTTP 500 with JSON': { status: 500, body: '{"pods":[]}' },
    'HTTP 404': { status: 404, body: 'Not Found' },
    'empty body': { status: 200, body: '' },
    'HTML sign-in page with status 200': { status: 200, type: 'text/html', body: '<!DOCTYPE html>\n<html><title>Sign in</title></html>' },
    '{"error"} with status 200': { status: 200, body: '{"error":"unauthorized"}' },
    '{"error"} together with a pod list': { status: 200, body: '{"error":"internal","pods":[]}' },
    'JSON without pods': { status: 200, body: '{}' },
    'pods: null': { status: 200, body: '{"pods":null}' },
    'pods of a wrong type': { status: 200, body: '{"pods":"none"}' },
    'truncated JSON': { status: 200, body: '{"pods":[{"name":"web-1"' },
    'a pod without a name': { status: 200, body: '{"pods":[{}]}' },
  };
  for (const [name, a] of Object.entries(broken)) {
    log = ''; answer = a;
    await ticks();
    check(`${name}: containers are kept`, alive && running() === 'sk_web-1 sk_web-2', { alive, running: running() });
    check(`${name}: reported in the log`, /keeping running pods/.test(log), log);
  }

  console.log('\n== the control plane is back ==');
  answer = list('web-2', 'web-3');
  check('the extra pod is removed, the missing one starts', await until(() => running() === 'sk_web-2 sk_web-3'), running());
  answer = list();
  check('a valid empty list removes every pod', await until(() => running() === ''), running());

  kubelet.kill();
  server.close();
  fs.rmSync(tmp, { recursive: true });
  console.log(`\n==== ${pass} passed, ${fail} failed ====`);
  process.exit(fail ? 1 : 0);
})();
