#!/usr/bin/env node
// The browser labs (web/labs/) on the real Code.gs: every lab starts unsolved,
// its check passes after the correct answer and fails after a plausible wrong
// one. A check that cannot fail checks nothing.
//
//   node hack/test-labs.js
'use strict';
const { loadControlPlane } = require('./sheet-mock');
const { createCluster } = require('../web/labs/sim');
const { labs } = require('../web/labs/labs');

let pass = 0, fail = 0;
const check = (name, ok, detail) => {
  if (ok) { pass++; console.log('  PASS', name); } else { fail++; console.log('  FAIL', name, '->', detail); }
};
const fresh = (lab) => {
  const c = createCluster(loadControlPlane, { scheduler: process.env.SCHEDULER, usage: lab.usage });
  lab.setup(c);
  return c;
};

labs.forEach(lab => {
  console.log(`\n== ${lab.id}: ${lab.title} ==`);
  let c = fresh(lab);
  const before = lab.check(c);
  check(`${lab.id}: unsolved at the start`, !before.done, before.detail);
  lab.solve(c);
  const after = lab.check(c);
  check(`${lab.id}: the correct answer passes`, after.done, after.detail);
  c = fresh(lab);
  lab.wrong(c);
  const wrong = lab.check(c);
  check(`${lab.id}: a wrong answer fails (${wrong.detail})`, !wrong.done, wrong.detail);
});

// What the taints and overcommit labs tell the learner: a rollout waits while a
// pod of the Deployment is Pending, so a changed spec alone never replaces it.
[['taints', 'trainer', 'tolerations', 'gpu'], ['overcommit', 'big', 'cpu_req', 1500]].forEach(([id, dep, col, val]) => {
  const lab = labs.find(l => l.id === id);
  const c = fresh(lab);
  c.edit('Deployments', dep, col, val); c.settle(10);
  const stuck = c.live(dep);
  check(`${id}: editing ${col} alone leaves the Pending pods with the old spec`,
    stuck.length > 0 && stuck.every(p => p.phase === 'Pending' && String(p[col]) !== String(val)), stuck.map(p => p.phase + ' ' + p[col]));
});

const ids = labs.map(l => l.id);
check('lab ids are unique', new Set(ids).size === ids.length, ids);
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
