[Русская версия](README.ru.md)

# sheeternetes-lab

Seven labs on the real `Code.gs` control plane, in the browser, and a one-off
run of the project's test suites on your own change of it.

**The web part** (`web: true`) serves static files. The page fetches `Code.gs`
and the test harness and runs them; a spreadsheet view shows the tabs, kubelets
heartbeat when you press the button, and each lab ends with a check: scale by
editing a cell, cordon a node, node affinity, taints and tolerations,
self-healing, overcommit and the empty `chosen` cell, the autoscaler as a tab.
The labs and the handbook open at `/labs/` and `/handbook/`.

**The runner** (`runner: true`) is a job. It lays the files of `patch` over the
repository tree and runs `task`: `test` (every `hack/test*.js`), `labs` (the lab
checks) or `scheduler` (the formula scheduler against the script one and the
on-prem one). The job completes with `VERDICT: PASS` or fails.

```yaml
runner: true
web: false
task: test
patch:
  - path: Code.gs
    content: |
      ...your Code.gs...
```

| parameter | default | what it does |
|---|---|---|
| `web` | `true` | serve the labs and the handbook |
| `replicas` | `1` | number of web replicas |
| `host` / `ingressClassName` | `""` | external host name and Ingress class |
| `runner` | `false` | run the suites as a job |
| `task` | `test` | `test`, `labs` or `scheduler` |
| `patch` | `[]` | files: `path` (relative, no `..`) and `content` |
| `images.web` / `images.runner` | `…/web`, `…/control-plane` | images |
| `runnerResources` | `500m` / `512Mi` | job resources |
