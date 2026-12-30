[Русская версия](README.ru.md)

# sheeternetes-calc

A Sheeternetes cluster whose control plane is a LibreOffice Calc workbook. The
workbook, `cluster.ods`, is open in LibreOffice in the pod, and you see it in
your browser: the Deployments tab holds what you want, the Pods and Nodes tabs
show what the cluster did. Type `5` into the replicas cell of a Deployment and
press Enter, and the cluster runs five pods; scale it with `kubectl`, and the new
rows appear in the Pods tab while you look at it.

## What runs

| Pod | What it does |
|---|---|
| `<release>` | LibreOffice Calc on a VNC screen (TigerVNC `Xvnc`, the `matchbox` window manager), noVNC to show that screen in the browser, and the on-prem apiserver of [sheeternetes-onprem](https://github.com/sncfoundation/sheeternetes-onprem), which schedules the Deployments of the workbook onto the nodes that heartbeat to it |
| `<release>-node-a`, `-b`, … | `demoNodes` simulated kubelets (`hack/fake-kubelet.js`): they heartbeat like `kubelet.sh` and report every pod they are given as Running, without Docker |
| `<release>-api` | the Kubernetes API facade (`facade: true`), so that `kubectl` and `k9s` drive the workbook |

The Secret `<release>-sheet` holds the apiserver URL (`url`), its token
(`token`) and the VNC password (`vncPassword`); the chart generates them, and
none of them passes through the form. The keys `url` and `token` are the ones a
Google Sheet's Secret has, so `kubelet.sh` and the facade take this cluster the
same way.

## The lab in the workbook

With `samples: true` the workbook has a Lab tab: the first of the browser labs,
in Calc. The goal is five pods of nginx; the steps say where to type; the cell
`B9` is the check, a formula over the Pods tab that Calc recomputes whenever the
apiserver writes it. It says `not yet: 3 of 5 nginx pods are Running` until five
nginx pods are Running, and `PASS` then. `tools/calc-smoke.py` answers it wrong
first (5 typed into the replicas of redis: the redis pods follow, the check stays
at `not yet`) and then right (5 in `C2`: `PASS`).

## Two writers, one workbook

A person editing the workbook in Calc and the apiserver writing the cluster's
state into it are two writers of one file. LibreOffice keeps the open document
in memory and saves it as a whole; an apiserver that rewrites the file on disk
would not be seen by the open document, and the next save in Calc would put the
stale copy back over the cluster's changes.

So the file has one writer, LibreOffice. It is started with a UNO listener on
`127.0.0.1:2002`, which only the containers of this pod can reach, and the
apiserver runs with `WORKBOOK=uno:/data/cluster.ods`: it reads and writes the
cells of the open document through UNO, and never touches the file.

* Every request of the apiserver reads the live cells. A number typed in Calc
  reaches the scheduler on the next kubelet heartbeat, whether or not anyone
  saved.
* The apiserver writes back only the cells it changed itself since it read them
  at the start of the request. A cell the person edited meanwhile is not among
  them, so it is never overwritten; the Pods rows it adds appear in Calc at once.
* Its writes are not undo steps: Ctrl+Z in Calc takes back what the person
  typed, and the cluster follows the restored value.
* LibreOffice stores the document to `/data/cluster.ods` every 15 seconds while
  it has unsaved changes. If the person closes the document, the next request of
  the apiserver opens it again.

How this was checked, on LibreOffice 24.2.7.2 of Ubuntu 24.04, the packages the
image is built from, with the scripts of `deploy/calc/` as uid 1000 and two
simulated kubelets heartbeating every 5 seconds: `tools/calc-smoke.py` opened
noVNC in headless Chromium, typed the password, went to `$Deployments.C2`
through the Name Box and typed `5` over the `3` of nginx. In two runs in a row
the apiserver read the new value at most 0.1 s after Enter, and five nginx pods
were Running 7.5 s and 8.4 s after it. Ctrl+Z put the `3` back, and the cluster
went back to three pods. Then redis was scaled to 6 through the apiserver, and
the copy of the Pods tab made in Calc (Ctrl+Shift+End, Ctrl+C, read from the
noVNC clipboard) listed `redis-1` to `redis-6`. The kubelets of this chart
heartbeat every 10 seconds, so here the pods follow a cell within about two
heartbeats. The undo history kept zero steps across heartbeats that
rewrote the heartbeat cells. A document closed through UNO was open again after
the next request (0.3 s). The workbook kept `nginx` at 6 replicas across a kill
and restart of LibreOffice and the apiserver, and LibreOffice opened it for
writing although the killed process had left its lock file.

The unit tests of the backend (`tests/test_unostore.py` in sheeternetes-onprem)
interleave the two writers on an in-memory document and include the negative
control: without the snapshot taken at read time, the same interleaving
overwrites the person's edit.

## Why this browser LibreOffice

Every pod of the catalog runs as non-root, with no capabilities and the
`RuntimeDefault` seccomp profile. Under those settings, in a Cozystack tenant:

* `lscr.io/linuxserver/libreoffice` (KasmVNC) did not start as uid 1000: its
  init stops with `/run belongs to uid 0 instead of 1000, has insecure and/or
  unworkable permissions, and we're lacking the privileges to fix it`.
* `collabora/code:24.04.13.2.1` (Collabora Online) stopped with `Failed to spawn
  coolforkit` after `unshare failed: Operation not permitted`. With
  `security.capabilities=false` it started and answered `/hosting/discovery`,
  logging `Security: Running without the capability to enter a chroot jail is ill
  advised`. It would also need a WOPI host, which hands it the file when a
  document is opened and takes the file back when Collabora saves it: the
  apiserver would again be a second writer of the file.
* LibreOffice from the Ubuntu packages, with TigerVNC, `matchbox` and noVNC,
  runs as uid 1000 with a read-only root and no capabilities, and its UNO
  listener gives the apiserver the open document itself. That is the image
  `ghcr.io/sncfoundation/sheeternetes/calc` (`deploy/Containerfile.calc`).

## Opening it

```bash
kubectl -n tenant-example get secret sheeternetes-calc-demo-sheet -o jsonpath='{.data.vncPassword}' | base64 -d; echo
kubectl -n tenant-example port-forward svc/sheeternetes-calc-demo 6080:80
```

Open `http://localhost:6080/` and enter the password. With `host` set, the same
page is served through an Ingress; noVNC asks for the same password there. The
apiserver is the Service `<release>-apiserver`, port 80, with the token of the
Secret; real `kubelet.sh` hosts join through it with `WEBAPP_URL` and `TOKEN`.
`kubectl` goes through the facade, as for the `sheeternetes` application:

```bash
kubectl -n tenant-example get secret sheeternetes-calc-demo-kubeconfig -o jsonpath='{.data.kubeconfig}' | base64 -d > calc.kubeconfig
kubectl -n tenant-example port-forward svc/sheeternetes-calc-demo-api 6443 &
kubectl --kubeconfig calc.kubeconfig scale deployment nginx --replicas=4
```

## Parameters

| parameter | default | what it does |
|---|---|---|
| `samples` | `true` | a new workbook starts with nginx x3 and redis x1 |
| `persistence.enabled` | `false` | keep the workbook on a PersistentVolumeClaim (kept on uninstall); off, an emptyDir and a restart begins a new workbook |
| `persistence.size` / `persistence.storageClass` | `1Gi` / `""` | the claim |
| `screen` | `1600x900` | the LibreOffice screen; the browser scales it to the window |
| `host` / `ingressClassName` | `""` | external host name of the Calc page, and the Ingress class |
| `resources.cpu` / `resources.memory` | `1` / `1536Mi` | limits of the LibreOffice container (it asks for 50m and 384Mi) |
| `demoNodes` | `3` | simulated kubelets; `0` for none |
| `demoNodeCPU` / `demoNodeMemory` | `4000` / `8192` | their size, in millicores and MiB |
| `facade` | `true` | the Kubernetes API facade |
| `images.calc` / `images.controlPlane` / `images.facade` | `…/calc`, `…/control-plane`, `…/kube-facade` | images |
