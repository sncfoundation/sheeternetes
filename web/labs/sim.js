// A Sheeternetes cluster that runs in one process: the REAL Code.gs control plane
// (loaded through hack/sheet-mock.js, exactly as hack/local-apiserver.js does) and
// simulated kubelets that heartbeat like hack/fake-kubelet.js. The browser labs
// and hack/test-labs.js both drive this file, so a lab's check is tested in CI
// on the same code the learner sees.
//
// The only things simulated here are the ones a browser cannot have: Docker
// hosts (a kubelet reports every pod it was told to run as Running) and the
// passage of time (a clock offset, so a 90-second heartbeat timeout does not
// take 90 seconds).
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.SheetSim = factory();
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const RealDate = Date;
  const TOKEN = 'CHANGE_ME_super_secret';

  function createCluster(loadControlPlane, opts) {
    opts = opts || {};
    let offset = 0;
    // Code.gs reads the time through Date only; this class shifts it by `offset`.
    class SimDate extends RealDate {
      constructor(...a) { if (a.length) super(...a); else super(RealDate.now() + offset); }
      static now() { return RealDate.now() + offset; }
    }
    const api = loadControlPlane({ scheduler: opts.scheduler, globals: { Date: SimDate } });
    // sheet-mock also exposes its globals on globalThis; the page keeps the real clock
    globalThis.Date = RealDate;
    api.ensureTabs();

    const kubelets = {};          // name -> { spec, up, running: {pod: deployment}, registered }
    const usage = opts.usage || (() => undefined);

    const post = (body) => JSON.parse(api.doPost({ postData: { contents: JSON.stringify(Object.assign({ token: TOKEN }, body)) } })._t);

    function heartbeat(name) {
      const k = kubelets[name];
      if (!k || !k.up) return null;
      const pods = Object.keys(k.running).map(pod => {
        const dep = k.running[pod];
        const r = { name: pod, phase: 'Running', container_id: 'sim-' + pod, logs: 'hello from ' + pod + ' on ' + name + '\n' };
        const u = usage(dep, k.cpu[pod]);
        if (u !== undefined) { r.cpu_usage = u; r.mem_usage = 16; }
        return r;
      });
      // like kubelet.sh, labels and taints come from the host's environment; the sim
      // sends them only when the node registers, so edits in the Nodes tab survive
      const first = !k.registered;
      const out = post({ action: 'heartbeat', node: name, ip: k.spec.ip, cpu_total: k.spec.cpu, mem_total: k.spec.mem,
        labels: first ? (k.spec.labels || '') : '', taints: first ? (k.spec.taints || '') : '', pods });
      k.registered = true;
      if (!Array.isArray(out.pods)) return out;
      const next = {}; const cpu = {};
      out.pods.filter(p => p.desired === 'Running').forEach(p => { next[p.name] = p.deployment; cpu[p.name] = Number(p.cpu_req) || 0; });
      k.running = next; k.cpu = cpu;
      return out;
    }

    const c = {
      api,
      TOKEN,
      state: {},                  // a lab keeps what it saw at setup here
      addNode(name, spec) {
        kubelets[name] = { spec: Object.assign({ ip: '10.0.0.' + (Object.keys(kubelets).length + 11), cpu: 2000, mem: 4096 }, spec || {}),
                           up: true, running: {}, cpu: {}, registered: false };
        heartbeat(name);
      },
      kubelets: () => Object.keys(kubelets).map(n => ({ name: n, up: kubelets[n].up, pods: Object.keys(kubelets[n].running).length })),
      stopKubelet(name) { if (kubelets[name]) { kubelets[name].up = false; kubelets[name].running = {}; } },
      startKubelet(name) { if (kubelets[name]) kubelets[name].up = true; },
      // one heartbeat from every running kubelet; each one runs reconcile() in Code.gs
      tick() { Object.keys(kubelets).forEach(heartbeat); },
      settle(n) { for (let i = 0; i < (n || 6); i++) c.tick(); },
      advance(seconds) { offset += seconds * 1000; c.tick(); },
      clock: () => new SimDate(),
      reconcile: () => api.reconcile(),
      op: (body) => JSON.parse(api.controlOp(Object.assign({ token: TOKEN }, body))._t),
      apply: (deployments) => c.op({ action: 'apply', deployments }),
      tab: (name) => api.readTab(name),
      grid: (name) => api._store[name],
      formulas: (name) => api._formulas[name] || {},
      // the learner's edit of one cell, as typing into Google Sheets does it
      setCell(tab, row, col, value) {
        const g = api._store[tab];
        while (g.length < row) g.push([]);
        const r = g[row - 1];
        while (r.length < col) r.push('');
        r[col - 1] = value;
      },
      // the same edit, addressed by the row's first column and the header name
      edit(tab, name, column, value) {
        const g = api._store[tab];
        const col = g[0].indexOf(column);
        if (col < 0) throw new Error(tab + ' has no column ' + column);
        let row = g.findIndex((r, i) => i > 0 && String(r[0]) === String(name));
        if (row < 0) {
          row = g.length;
          for (let i = 1; i < g.length; i++) if (!g[i] || g[i].every(x => x === '' || x === undefined)) { row = i; break; }
          c.setCell(tab, row + 1, 1, name);
        }
        c.setCell(tab, row + 1, col + 1, value);
      },
      live: (deployment) => c.tab('Pods').filter(p => p.deployment === deployment && p.phase !== 'Terminating' && p.phase !== 'Deleted'),
      running: (deployment) => c.tab('Pods').filter(p => p.deployment === deployment && p.phase === 'Running'),
      node: (name) => c.tab('Nodes').find(n => n.name === name),
      events: () => c.tab('Events'),
    };
    return c;
  }

  return { createCluster, TOKEN };
}));
