// The lab page: a spreadsheet view of the cluster's tabs, the lab text and its check.
(function () {
  'use strict';
  const $ = (sel, el) => (el || document).querySelector(sel);
  const h = (tag, attrs, ...kids) => {
    const el = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => { if (k === 'html') el.innerHTML = v; else if (k.startsWith('on')) el.addEventListener(k.slice(2), v); else el.setAttribute(k, v); });
    kids.flat().forEach(k => el.append(k));
    return el;
  };
  const params = new URLSearchParams(location.search);
  const labs = window.SheetLabs.labs;
  const TABS = ['Deployments', 'Nodes', 'Pods', 'Events', 'Autoscale', 'Logs'];
  // What the learner may type into: the desired state, and the node fields an operator owns
  const EDITABLE = {
    Deployments: () => true,
    Nodes: (col) => ['schedulable', 'labels', 'taints'].includes(col),
    Autoscale: (col, i) => i < 4,
  };
  const colName = (n) => { let s = ''; n++; while (n > 0) { const m = (n - 1) % 26; s = String.fromCharCode(65 + m) + s; n = Math.floor((n - 1) / 26); } return s; };
  const parse = (v) => {
    const t = v.trim();
    if (/^(true|false)$/i.test(t)) return t.toUpperCase() === 'TRUE';
    if (t !== '' && !isNaN(Number(t))) return Number(t);
    return t;
  };
  const show = (v) => (v === true ? 'TRUE' : v === false ? 'FALSE' : v === undefined || v === null ? '' : String(v));

  function listPage(root) {
    root.append(h('div', { class: 'list' },
      h('h1', {}, 'Sheeternetes labs'),
      h('p', {}, 'Each lab runs the real Code.gs control plane in your browser, with the same harness that tests it in CI. The spreadsheet below the lab text is the cluster: you change a cell, the kubelets heartbeat, the control loop reconciles. A check at the end says whether you reached the goal.'),
      h('ol', {}, labs.map(l => h('li', {},
        h('a', { href: '?lab=' + l.id, 'data-lab': l.id }, l.title), h('br'),
        h('span', { class: 'goal', html: l.goal }))))));
  }

  async function labPage(root, lab) {
    const loadControlPlane = await window.loadSheeternetes('src/');
    const c = window.SheetSim.createCluster(loadControlPlane, { usage: lab.usage });
    lab.setup(c);
    let tab = 'Deployments';
    let sel = null;       // [row, col] of the selected cell
    let editing = null;

    const verdict = h('div', { class: 'verdict', id: 'verdict' });
    const kube = h('div', { class: 'kubelets' });
    const sheet = h('div', { class: 'sheet' });
    const tabs = h('div', { class: 'tabs' });
    const fbar = h('div', { class: 'fbar' }, h('span', { class: 'addr' }), h('span', { class: 'content' }));
    const clock = h('span', { class: 'clock' });

    const act = (fn) => () => { fn(); render(); };
    const toolbar = h('div', { class: 'toolbar' },
      h('button', { class: 'primary', id: 'heartbeat', onclick: act(() => c.tick()) }, 'Heartbeat'),
      h('button', { id: 'advance', onclick: act(() => c.advance(30)) }, '+30 s'),
      h('button', { id: 'reconcile', onclick: act(() => c.reconcile()), title: 'The one-minute timer trigger of Code.gs' }, 'Run reconcile()'),
      h('button', { id: 'addrow', onclick: act(() => { const g = c.grid(tab); g.push([]); }) }, 'Add row'),
      h('button', { id: 'check', onclick: act(() => {}) }, 'Check'),
      clock);

    root.append(h('div', { class: 'lab' },
      h('aside', {},
        h('p', {}, h('a', { href: './' }, 'All labs')),
        h('h1', {}, lab.title),
        h('p', { html: '<b>Goal.</b> ' + lab.goal }),
        h('ol', {}, lab.steps.map(s => h('li', { html: s }))),
        verdict,
        kube),
      h('div', { class: 'work' }, toolbar, fbar, sheet, tabs)));

    function renderGrid() {
      const g = c.grid(tab) || [[]];
      if (tab === 'Pods' || tab === 'Autoscale') c.tab(tab);   // reading recalculates the formulas, as a Sheet does on edit
      const width = Math.max(...g.map(r => (r || []).length), 1);
      const f = c.formulas(tab);
      const header = g[0] || [];
      const table = h('table', { class: 'grid', id: 'grid' });
      table.append(h('thead', {}, h('tr', {}, h('th', {}), Array.from({ length: width }, (_, i) => h('th', {}, colName(i))))));
      const body = h('tbody');
      g.forEach((row, r) => {
        const tr = h('tr', {}, h('th', { class: 'row' }, String(r + 1)));
        for (let i = 0; i < width; i++) {
          const v = (row || [])[i];
          const formula = f[(r + 1) + ',' + (i + 1)];
          const may = r > 0 && EDITABLE[tab] && EDITABLE[tab](header[i], i) && !formula;
          const td = h('td', { class: (may ? 'edit' : 'ro') + (formula ? ' formula' : '') + (sel && sel[0] === r && sel[1] === i ? ' sel' : ''),
            'data-cell': colName(i) + (r + 1), title: show(v) });
          if (editing && editing[0] === r && editing[1] === i) {
            const inp = h('input', { value: show(v) });
            inp.addEventListener('keydown', (e) => {
              if (e.key === 'Enter') { c.setCell(tab, r + 1, i + 1, parse(inp.value)); editing = null; render(); }
              if (e.key === 'Escape') { editing = null; render(); }
            });
            inp.addEventListener('blur', () => { if (editing) { c.setCell(tab, r + 1, i + 1, parse(inp.value)); editing = null; render(); } });
            td.append(inp);
            setTimeout(() => { inp.focus(); inp.select(); });
          } else td.textContent = show(v);
          td.addEventListener('click', () => { if (sel && sel[0] === r && sel[1] === i && may) editing = [r, i]; sel = [r, i]; render(); });
          td.addEventListener('dblclick', () => { if (may) { sel = [r, i]; editing = [r, i]; render(); } });
          tr.append(td);
        }
        body.append(tr);
      });
      table.append(body);
      sheet.replaceChildren(table);
      if (sel) {
        const formula = f[(sel[0] + 1) + ',' + (sel[1] + 1)];
        const v = (g[sel[0]] || [])[sel[1]];
        $('.addr', fbar).textContent = colName(sel[1]) + (sel[0] + 1);
        const content = $('.content', fbar);
        content.replaceChildren(formula ? h('span', {}, h('span', { class: 'fx' }, 'fx '), formula) : show(v));
      } else { $('.addr', fbar).textContent = ''; $('.content', fbar).textContent = ''; }
    }

    function render() {
      renderGrid();
      tabs.replaceChildren(...TABS.filter(t => c.grid(t)).map(t => h('button', { class: t === tab ? 'on' : '', 'data-tab': t,
        onclick: () => { tab = t; sel = null; editing = null; render(); } }, t)));
      clock.textContent = 'Sheet time ' + c.clock().toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
      kube.replaceChildren(h('b', {}, 'Kubelets'), h('table', {}, c.kubelets().map(k => h('tr', {},
        h('td', {}, k.name), h('td', {}, k.up ? 'running, ' + k.pods + ' pods' : 'stopped'),
        h('td', {}, h('button', { 'data-kubelet': k.name, onclick: act(() => (k.up ? c.stopKubelet(k.name) : c.startKubelet(k.name))) }, k.up ? 'Stop' : 'Start'))))));
      const v = lab.check(c);
      verdict.className = 'verdict' + (v.done ? ' done' : '');
      verdict.setAttribute('data-done', v.done ? '1' : '0');
      verdict.replaceChildren(h('b', {}, v.done ? 'Done' : 'Not yet'), v.detail);
    }
    render();
  }

  async function main() {
    const root = $('#app');
    const id = params.get('lab');
    const lab = id && window.SheetLabs.byId(id);
    try {
      if (lab) { document.title = lab.title + ' — Sheeternetes labs'; await labPage(root, lab); } else listPage(root);
      document.body.setAttribute('data-ready', '1');
    } catch (e) {
      root.append(h('p', { class: 'error' }, 'The lab could not start: ' + e.message));
      document.body.setAttribute('data-ready', 'error');
      throw e;
    }
  }
  main();
}());
