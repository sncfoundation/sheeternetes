[Русская версия](README.ru.md)

# sheeternetes

The orchestrator side of a Sheeternetes cluster in a Cozystack tenant. The
control plane of Sheeternetes is a spreadsheet, so the application installs
what talks to it: in demo mode the spreadsheet itself, kept in memory; the
Kubernetes API in front of it; and the Virtual Kubelet that makes it a node of
a tenant Kubernetes.

## Modes

**`demo`** runs the real `Code.gs` on an in-memory Sheet (`hack/local-apiserver.js`)
with a generated token, and `demoNodes` simulated kubelets (`hack/fake-kubelet.js`,
`node-a`, `node-b`, …) that report every pod they are given as Running. No
Google account is needed. State lives in the pod's memory and starts over on a
restart.

**`google`** uses your Sheet. Create a Secret with its Web App URL and token and
give its name in `sheetSecret`:

```
kubectl -n tenant-<name> create secret generic my-sheet \
  --from-literal=url=https://script.google.com/macros/s/XXXX/exec \
  --from-literal=token=your-secret
```

## Parameters

| parameter | default | what it does |
|---|---|---|
| `mode` | `demo` | `demo` or `google` |
| `sheetSecret` | `""` | google: Secret with the keys `url` and `token` |
| `demoNodes` | `3` | demo: number of simulated kubelets, 1 to 8 |
| `demoNodeCPU` / `demoNodeMemory` | `4000` / `8192` | demo: capacity of each node, millicores and MiB |
| `samples` | `true` | demo: start with the sample Deployments of `setup()` |
| `scheduler` | `formula` | demo: `formula` or `script` |
| `facade` | `true` | serve the Kubernetes API; kubeconfig in the Secret `<release>-kubeconfig` |
| `virtualKubelet.cluster` | `""` | a Kubernetes application of this tenant to join as a node |
| `virtualKubelet.nodeName` | `sheet` | name of that node |
| `images.*` | `ghcr.io/sncfoundation/sheeternetes/…` | control plane, facade, Virtual Kubelet |

## Using it

```
kubectl -n tenant-<name> get secret sheeternetes-<app>-kubeconfig -o jsonpath='{.data.kubeconfig}' | base64 -d > sheet.kubeconfig
kubectl -n tenant-<name> port-forward svc/sheeternetes-<app>-api 6443 &
kubectl --kubeconfig sheet.kubeconfig get pods
```

With `virtualKubelet.cluster: dev`, the tenant Kubernetes `dev` gets the node
`sheet`; a pod that selects `sheeternetes.io/sheet: "true"` and tolerates the
taint of the same name runs in the spreadsheet
(`virtual-kubelet/examples/hello-pod.yaml`).
