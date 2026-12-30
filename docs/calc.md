# Sheeternetes in LibreOffice Calc

Sheeternetes began as a Google Sheet, and that sheet needs a Google account and
the internet. Sheeternetes Calc keeps the idea and drops the dependency: the
control plane is a LibreOffice Calc workbook, a file in a volume of the
cluster, and Calc runs in the same pod, shown in your browser. You change the
cluster by typing into a cell, and you watch the cluster change the workbook
while you look at it.

## What runs in the pod

One pod holds the whole control plane:

| Container | What it does |
| --- | --- |
| `seed` (init) | lays out a new workbook, `cluster.ods`, with the tabs of Sheeternetes, the samples nginx and redis, and the Lab tab; keeps a workbook that is already there |
| `libreoffice` | a virtual X display (TigerVNC, on localhost only) with Calc, which opens the workbook and listens for UNO on `127.0.0.1:2002` |
| `novnc` | noVNC behind websockify, the page that shows the display in a browser; it asks for the VNC password of the order |
| `apiserver` | the apiserver of [sheeternetes-onprem](https://github.com/sncfoundation/sheeternetes-onprem), with the verbs of `Code.gs`, working on the open document |

Next to it run simulated kubelets (`demoNodes`, three by default), which join
as nodes and report every pod they are given as Running, and the API facade,
which lets `kubectl` talk to the workbook.

## Opening it

The order keeps its secrets in the Secret `<release>-sheet`: the address and
token of the apiserver, and `vncPassword`, the eight characters that noVNC asks
for. For an order called `demo` in the tenant `example`:

```sh
kubectl -n tenant-example get secret sheeternetes-calc-demo-sheet -o jsonpath='{.data.vncPassword}' | base64 -d; echo
kubectl -n tenant-example port-forward service/sheeternetes-calc-demo 6080:80
```

Open <http://localhost:6080/> and enter the password. Calc shows the workbook
with the tabs Deployments, Nodes, Pods, Events, Images, Layers, Secrets,
Gateways, Routes, Logs and Lab.

To get from one tab to another, click the tabs at the bottom, or type a cell
such as `$Deployments.C2` into the Name Box left of the formula bar and press
Enter. The keyboard shortcuts that switch sheets did not reach Calc reliably
through VNC in our tests.

## The first lab

The Lab tab sets one task: run five pods of nginx without a command line. Row 2
of Deployments is nginx with three replicas; select `C2`, type `5` and press
Enter. On the next heartbeat of a kubelet the apiserver reads the new number,
the scheduler places two more pods, and their rows appear in the Pods tab. The
cell `B9` of the Lab tab is the check, a formula over the Pods tab:

```
=IF($B$8=5;"PASS";"not yet: "&$B$8&" of 5 nginx pods are Running")
```

It says `not yet: 3 of 5 nginx pods are Running` until five nginx pods are
Running, and then `PASS`. Calc recomputes it every time the apiserver writes the
Pods tab. If you type the 5 into the replicas of redis instead, redis gets five
pods and the check stays at `not yet`.

Ctrl+Z takes your edit back, and the cluster follows the restored number.

## kubectl

The API facade serves the workbook as a Kubernetes API. Its kubeconfig is in the
Secret `<release>-kubeconfig` and points at `127.0.0.1:6443`:

```sh
kubectl -n tenant-example get secret sheeternetes-calc-demo-kubeconfig -o jsonpath='{.data.kubeconfig}' | base64 -d > calc.kubeconfig
kubectl -n tenant-example port-forward service/sheeternetes-calc-demo-api 6443 &
kubectl --kubeconfig calc.kubeconfig get pods
kubectl --kubeconfig calc.kubeconfig scale deployment nginx --replicas=2
```

The `scale` arrives in Calc as a `2` in `Deployments.C2`.

## Two writers, one workbook

A person in Calc and the apiserver both change the workbook. If the apiserver
rewrote the file on disk, the document open in Calc would not see it, and the
next save in Calc would put the old copy back over the cluster. So the file has
one writer, LibreOffice, and the apiserver works on the open document through
UNO:

* every request of the apiserver reads the live cells, so a number typed in
  Calc counts at once, saved or not;
* the apiserver writes back only the cells it changed itself since that read, so
  it never overwrites a cell that the person edited meanwhile;
* its writes are not undo steps, so Ctrl+Z takes back only what the person typed;
* LibreOffice stores the document every 15 seconds while it has unsaved changes,
  and the apiserver opens the document again if somebody closed it.

The measurements behind these sentences, and the reasons for this way of
showing LibreOffice in a browser instead of Collabora Online or a KasmVNC
image, are in the
[README of the chart](https://github.com/sncfoundation/sheeternetes/blob/master/marketplace/repos/sheeternetes/packages/apps/sheeternetes-calc/README.md).

## Keeping the workbook

By default the workbook lives in an `emptyDir` and starts anew with every pod.
With `persistence.enabled` it lives in a volume of `persistence.size` (1 GiB),
survives restarts and updates, and stays when the order is deleted; delete the
volume `<release>-data` yourself when you no longer need it.

## Testing it

`tools/calc-smoke.py` does in a headless Chromium what this chapter describes:
it enters the VNC password, answers the lab wrong and then right, types into
`Deployments.C2` through the Name Box, waits for the pods, presses Ctrl+Z,
scales redis through the apiserver, and reads the Pods tab back out of Calc
through the noVNC clipboard. `hack/e2e-calc.sh` runs it on kind in CI, together
with `kubectl` through the facade and a restart with a volume, and
`tools/sandbox-e2e.sh` (with `ONLY=calc`) runs it in a Cozystack tenant.
