// The Sheeternetes labs. Each lab is a starting cluster (setup), the learner's
// goal and steps, and a check that reads the Sheet and says whether the goal is
// reached. `solve` and `wrong` are a correct and a plausible incorrect answer:
// hack/test-labs.js applies both and requires the check to pass on the first
// and fail on the second, so no check here can pass by accident.
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.SheetLabs = factory();
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const threeNodes = (c, extra) => {
    ['node-a', 'node-b', 'node-c'].forEach(n => c.addNode(n, Object.assign({ cpu: 2000, mem: 4096 }, (extra || {})[n] || {})));
  };
  const web = (replicas) => ({ name: 'web', image: 'traefik/whoami', replicas, cpu_req: 100, mem_req: 64, command: '' });
  const result = (done, detail) => ({ done: !!done, detail });
  const countOn = (pods, node) => pods.filter(p => p.node === node).length;

  const labs = [
    {
      id: 'scale',
      title: 'Scale a Deployment by editing a cell',
      goal: 'Run six replicas of <code>web</code> without touching a command line.',
      steps: [
        'Open the <b>Deployments</b> tab. Row 2 is the Deployment <code>web</code> with two replicas.',
        'Select cell <b>C2</b> (<code>replicas</code>), type <code>6</code> and press Enter. This is the whole <code>kubectl scale</code>.',
        'Press <b>Heartbeat</b> two or three times. Every heartbeat of a kubelet runs <code>reconcile()</code> in Code.gs: it creates the missing pods, the formula in the <code>chosen</code> column places them, and the next heartbeat reports them Running.',
        'Open the <b>Pods</b> tab and the <b>Events</b> tab to see what the control loop did.',
      ],
      setup(c) { threeNodes(c); c.apply([web(2)]); c.settle(); },
      check(c) {
        const want = Number((c.tab('Deployments').find(d => d.name === 'web') || {}).replicas);
        const run = c.running('web').length;
        if (want !== 6) return result(false, `Deployments says replicas = ${want}; the goal is 6.`);
        if (run !== 6) return result(false, `6 replicas are declared, ${run} are Running so far. Press Heartbeat.`);
        return result(true, 'Six pods of web are Running: the desired state in a cell became the observed state in the Pods tab.');
      },
      solve(c) { c.edit('Deployments', 'web', 'replicas', 6); c.settle(); },
      wrong(c) { c.edit('Deployments', 'web', 'replicas', 5); c.settle(); },
    },
    {
      id: 'cordon',
      title: 'Cordon a node',
      goal: 'Take <code>node-a</code> out of scheduling and scale <code>web</code> to six replicas: the pod already on <code>node-a</code> keeps running, and no new pod lands there.',
      steps: [
        'Open the <b>Nodes</b> tab and set the <code>schedulable</code> cell of <code>node-a</code> to <code>FALSE</code>. This is <code>kubectl cordon node-a</code>.',
        'In <b>Deployments</b>, set the <code>replicas</code> of <code>web</code> to <code>6</code>.',
        'Press <b>Heartbeat</b> until all six pods are Running. Look at the <code>node</code> column of the <b>Pods</b> tab.',
      ],
      setup(c) { threeNodes(c); c.apply([web(3)]); c.settle(); c.state.onA = countOn(c.live('web'), 'node-a'); },
      check(c) {
        const a = c.node('node-a') || {};
        const pods = c.running('web');
        if (String(a.schedulable).toUpperCase() !== 'FALSE') return result(false, 'node-a is still schedulable.');
        if (pods.length !== 6) return result(false, `${pods.length} of 6 pods of web are Running.`);
        const onA = countOn(c.live('web'), 'node-a');
        if (onA !== c.state.onA) return result(false, `node-a runs ${onA} pods of web, it ran ${c.state.onA} before the cordon.`);
        return result(true, `Six pods are Running; node-a kept its ${onA} pod and took no new ones.`);
      },
      solve(c) { c.edit('Nodes', 'node-a', 'schedulable', false); c.edit('Deployments', 'web', 'replicas', 6); c.settle(); },
      wrong(c) { c.edit('Deployments', 'web', 'replicas', 6); c.settle(); c.edit('Nodes', 'node-a', 'schedulable', false); c.settle(); },
    },
    {
      id: 'affinity',
      title: 'Node affinity with node_selector',
      goal: 'Label <code>node-b</code> with <code>disk=ssd</code> and make both pods of <code>db</code> run there and only there.',
      steps: [
        'In the <b>Nodes</b> tab, write <code>disk=ssd</code> into the <code>labels</code> cell of <code>node-b</code> (a kubelet would set it with <code>NODE_LABELS=disk=ssd</code>).',
        'In the <b>Deployments</b> tab, write <code>disk=ssd</code> into the <code>node_selector</code> cell of <code>db</code>.',
        'Press <b>Heartbeat</b> several times. The pods spec changed, so the control loop rolls them one at a time, and the formula sends each new pod to a node whose labels contain the selector.',
      ],
      setup(c) { threeNodes(c); c.apply([{ name: 'db', image: 'redis:alpine', replicas: 2, cpu_req: 150, mem_req: 128, command: '' }]); c.settle(); },
      check(c) {
        const b = c.node('node-b') || {};
        const dep = c.tab('Deployments').find(d => d.name === 'db') || {};
        if (!String(b.labels || '').split(',').map(s => s.trim()).includes('disk=ssd')) return result(false, 'node-b has no label disk=ssd.');
        if (String(dep.node_selector).trim() !== 'disk=ssd') return result(false, 'db has no node_selector disk=ssd.');
        const pods = c.live('db');
        const off = pods.filter(p => p.node !== 'node-b');
        if (pods.length !== 2 || off.length) return result(false, `${off.length} pods of db are not on node-b yet. Press Heartbeat.`);
        if (c.running('db').length !== 2) return result(false, 'Both pods are on node-b, not Running yet.');
        return result(true, 'Both pods of db run on node-b, the only node whose labels match the selector.');
      },
      solve(c) { c.edit('Nodes', 'node-b', 'labels', 'disk=ssd'); c.edit('Deployments', 'db', 'node_selector', 'disk=ssd'); c.settle(10); },
      wrong(c) { c.edit('Nodes', 'node-c', 'labels', 'disk=ssd'); c.edit('Deployments', 'db', 'node_selector', 'disk=ssd'); c.settle(10); },
    },
    {
      id: 'taints',
      title: 'Taints and tolerations',
      goal: 'Run <code>trainer</code> on the GPU node <code>node-c</code> while its taint keeps every other pod away.',
      steps: [
        '<code>node-c</code> registered with the label <code>gpu=true</code> and the taint <code>gpu=true:NoSchedule</code>. The pod of <code>trainer</code> selects <code>gpu=true</code>, so it can go only to <code>node-c</code>, and the taint repels it: its <code>chosen</code> cell is empty and it stays Pending.',
        'Do not remove the taint. Instead, write <code>gpu</code> into the <code>tolerations</code> cell of <code>trainer</code> in the <b>Deployments</b> tab.',
        'Press <b>Heartbeat</b> and look at the Pods tab: the Pending pod still has no toleration. Sheeternetes rolls a changed spec one pod at a time and waits while any pod of the Deployment is Pending, so a pod that never started is not replaced. Restart the rollout yourself: set the <code>replicas</code> of <code>trainer</code> to <code>0</code>, press <b>Heartbeat</b>, then set it back to <code>1</code>.',
        'Press <b>Heartbeat</b> until <code>trainer</code> is Running. The pods of <code>web</code> still avoid <code>node-c</code>.',
      ],
      setup(c) {
        threeNodes(c, { 'node-c': { labels: 'gpu=true', taints: 'gpu=true:NoSchedule' } });
        c.apply([web(4), { name: 'trainer', image: 'busybox', replicas: 1, cpu_req: 500, mem_req: 256, command: 'sleep 3600', node_selector: 'gpu=true' }]);
        c.settle();
      },
      check(c) {
        const n = c.node('node-c') || {};
        if (!/gpu=true(:NoSchedule)?/.test(String(n.taints || ''))) return result(false, 'node-c lost its taint; the goal is to tolerate it, not to remove it.');
        const t = c.running('trainer');
        if (t.length !== 1 || t[0].node !== 'node-c') return result(false, 'trainer is not Running on node-c yet.');
        const leaked = c.live('web').filter(p => p.node === 'node-c').length;
        if (leaked) return result(false, `${leaked} pods of web landed on node-c.`);
        return result(true, 'trainer runs on node-c, and the taint still keeps web off it.');
      },
      solve(c) {
        c.edit('Deployments', 'trainer', 'tolerations', 'gpu'); c.settle(2);
        c.edit('Deployments', 'trainer', 'replicas', 0); c.settle(2);
        c.edit('Deployments', 'trainer', 'replicas', 1); c.settle();
      },
      wrong(c) { c.edit('Nodes', 'node-c', 'taints', ''); c.settle(); },
    },
    {
      id: 'selfheal',
      title: 'Self-healing after a node failure',
      goal: 'Kill the kubelet of <code>node-c</code> and watch the control loop move its pods to the surviving nodes.',
      steps: [
        'In the <b>Kubelets</b> panel, press <b>Stop</b> next to <code>node-c</code>. Its host stops sending heartbeats, and its containers are gone.',
        'Nothing happens at once: the node is Ready until its last heartbeat is more than 90 seconds old (<code>HEARTBEAT_TIMEOUT_MS</code> in Code.gs). Press <b>+30 s</b> four times to move the clock.',
        'Each step heartbeats the surviving kubelets. Watch the <b>Nodes</b> tab turn <code>node-c</code> NotReady and the <b>Events</b> tab record the evictions; then the pods come back on <code>node-a</code> and <code>node-b</code>.',
      ],
      setup(c) { threeNodes(c); c.apply([web(6)]); c.settle(); },
      check(c) {
        const n = c.node('node-c') || {};
        if (n.status !== 'NotReady') return result(false, `node-c is ${n.status || 'missing'}; it must miss its heartbeats for more than 90 seconds.`);
        if (!c.events().some(e => /evicted from node-c/.test(e.message))) return result(false, 'No pod was evicted from node-c yet.');
        const pods = c.running('web');
        if (pods.length !== 6 || pods.some(p => p.node === 'node-c')) return result(false, `${pods.filter(p => p.node !== 'node-c').length} of 6 pods of web run on the surviving nodes.`);
        return result(true, 'node-c is NotReady, its pods were evicted and all six run on node-a and node-b again.');
      },
      solve(c) { c.stopKubelet('node-c'); for (let i = 0; i < 4; i++) c.advance(30); c.settle(); },
      wrong(c) { c.stopKubelet('node-c'); c.settle(); },
    },
    {
      id: 'overcommit',
      title: 'Overcommit and the empty cell',
      goal: 'Make both pods of <code>big</code> run on the existing three nodes.',
      steps: [
        'Each node has 2000 millicores. <code>big</code> asks for 2500 per pod, so no node fits it. Open the <b>Pods</b> tab: the <code>chosen</code> cell of each <code>big</code> pod is empty, which is how the formula says Unschedulable, and the <code>message</code> column explains it. Click a <code>chosen</code> cell to read the formula in the formula bar.',
        'Do not add nodes and do not raise their capacity. Change the <code>cpu_req</code> of <code>big</code> in the <b>Deployments</b> tab to a value a node can hold, for example <code>1500</code>.',
        'The two Pending pods keep the old request: a rollout waits while any pod is Pending, so it never replaces them. Set the <code>replicas</code> of <code>big</code> to <code>0</code>, press <b>Heartbeat</b>, and set it back to <code>2</code>.',
        'Press <b>Heartbeat</b> until both pods are Running.',
      ],
      setup(c) { threeNodes(c); c.apply([{ name: 'big', image: 'nginx:alpine', replicas: 2, cpu_req: 2500, mem_req: 256, command: '' }]); c.settle(); },
      check(c) {
        const nodes = c.tab('Nodes');
        if (nodes.length !== 3 || nodes.some(n => Number(n.cpu_total) !== 2000)) return result(false, 'The nodes changed; the goal is to fit the pods into the cluster as it is.');
        const run = c.running('big').length;
        const dep = c.tab('Deployments').find(d => d.name === 'big') || {};
        if (Number(dep.replicas) !== 2) return result(false, `big must keep 2 replicas, it has ${dep.replicas}.`);
        if (run !== 2) return result(false, `${run} of 2 pods of big are Running.`);
        return result(true, `Both pods of big run with cpu_req ${dep.cpu_req}.`);
      },
      solve(c) {
        c.edit('Deployments', 'big', 'cpu_req', 1500); c.settle(2);
        c.edit('Deployments', 'big', 'replicas', 0); c.settle(2);
        c.edit('Deployments', 'big', 'replicas', 2); c.settle();
      },
      wrong(c) { c.edit('Deployments', 'big', 'replicas', 1); c.edit('Deployments', 'big', 'cpu_req', 1500); c.settle(); },
    },
    {
      id: 'autoscale',
      title: 'The HorizontalPodAutoscaler is a tab',
      goal: 'Autoscale <code>burner</code> on CPU with a target of 50% and at most three replicas, and watch the row turn red when it hits the ceiling.',
      steps: [
        '<code>burner</code> is a busy loop that asks for 200 millicores and uses 600. In this lab the kubelets report that usage from <code>docker stats</code> on every heartbeat, as <code>kubelet.sh</code> does.',
        'Open the <b>Autoscale</b> tab and fill row 2: <code>burner</code>, <code>50</code>, <code>1</code>, <code>3</code> (deployment, target_cpu, min_replicas, max_replicas). The four columns to the right are formulas: Google Sheets computes the current replicas, the CPU percentage, the desired replicas and the status.',
        'Press <b>Heartbeat</b> a few times. The control loop copies <code>desired_replicas</code> into the Deployments tab; the status ends as <code>LimitedByMax</code>, because the load wants more than three.',
      ],
      setup(c) { threeNodes(c); c.apply([{ name: 'burner', image: 'busybox', replicas: 1, cpu_req: 200, mem_req: 32, command: 'while :; do :; done' }]); c.settle(); },
      usage: (deployment, cpuReq) => (deployment === 'burner' ? cpuReq * 3 : 10),
      check(c) {
        const row = c.tab('Autoscale').find(r => r.deployment === 'burner');
        if (!row) return result(false, 'The Autoscale tab has no row for burner.');
        if (Number(row.target_cpu) !== 50 || Number(row.max_replicas) !== 3) return result(false, 'The row must say target_cpu 50 and max_replicas 3.');
        const dep = c.tab('Deployments').find(d => d.name === 'burner') || {};
        if (Number(dep.replicas) !== 3 || c.running('burner').length !== 3) return result(false, `burner has ${dep.replicas} replicas declared and ${c.running('burner').length} Running; the autoscaler should reach 3.`);
        if (row.status !== 'LimitedByMax') return result(false, `The status is ${row.status || 'empty'}; press Heartbeat again.`);
        return result(true, 'The formulas scaled burner to its maximum of three and painted the row LimitedByMax.');
      },
      solve(c) { ['burner', 50, 1, 3].forEach((v, i) => c.setCell('Autoscale', 2, i + 1, v)); c.settle(8); },
      wrong(c) { ['burner', 50, 1, 2].forEach((v, i) => c.setCell('Autoscale', 2, i + 1, v)); c.settle(8); },
    },
  ];

  return { labs, byId: (id) => labs.find(l => l.id === id) };
}));
