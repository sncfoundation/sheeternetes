# Installing Sheeternetes

*Русская версия: [INSTALL.ru.md](INSTALL.ru.md)*

[What Sheeternetes is](README.md) · [Handbook](https://sncfoundation.github.io/sheeternetes/handbook/) · [Labs](https://sncfoundation.github.io/sheeternetes/labs/)

## What you will get

Sheeternetes is a container orchestrator whose control plane is a spreadsheet.
Release v0.0.0.0.0.10 has five applications:

| Application | What it gives you | Cozystack | Any Kubernetes | Your own computer |
|---|---|---|---|---|
| Sheeternetes | the orchestrator in demo mode (the real `Code.gs` on an in-memory Sheet, with simulated kubelets) or in front of your own Google Sheet; `kubectl` through an API facade; optionally the Sheet as a node of a tenant Kubernetes | yes | yes; the Virtual Kubelet needs an admin kubeconfig in a Secret, as Cozystack keeps one for each tenant Kubernetes | yes: the Sheet in your Google account, `kubelet.sh` on any machine with Docker ([Quickstart](README.md#quickstart)) |
| Sheeternetes Calc | a cluster whose control plane is a LibreOffice Calc workbook, open in your browser: type a number into a cell and the pods follow | yes | yes | yes, on Linux with LibreOffice ([below](#on-your-own-computer)) |
| Sheeternetes Lab | seven labs in the browser on the real `Code.gs`, and a job that runs the test suites on your own change | yes | yes | [online](https://sncfoundation.github.io/sheeternetes/labs/) |
| Sheeternetes Handbook | this documentation, served next to the cluster | yes | yes | [online](https://sncfoundation.github.io/sheeternetes/handbook/) |
| Sheeternetes Workbench | Sheeternetes, the labs and the handbook (and Calc, if you ask) ordered as one | yes | no: it orders its parts as artifacts of the connected catalog, which only Cozystack has; install the parts one by one | no |

## In Cozystack

### What you need

- Cozystack 1.7.0 or later: the first release whose `cozypkg` has `tap`, the command that connects a catalog.
- To connect the catalog, administrator access to the Cozystack cluster; to order, access to a tenant.
- `cozypkg`, `kubectl`, and the [Flux command line](https://fluxcd.io/flux/installation/#install-the-flux-cli): `cozypkg tap` downloads the catalog with `flux pull artifact`. To check the signature of the catalog when you connect it, also [cosign](https://docs.sigstore.dev/cosign/system_config/installation/).
- Nothing else has to be switched on. A tenant Kubernetes is needed only if you want the Sheet as a node of it.
- In the quota of the tenant, with the default settings:

| Application | CPU requests / limits | Memory requests / limits | Disk |
|---|---|---|---|
| Sheeternetes | 0.09 / 2.1 | 192 MiB / 672 MiB | none |
| Sheeternetes Calc | 0.12 / 2.9 | 608 MiB / 2336 MiB | none; 1 GiB with `persistence.enabled` |
| Sheeternetes Lab | 0.01 / 0.2, and 0.5 / 0.5 while a test job runs | 16 MiB / 64 MiB, and 512 MiB for the job | none |
| Sheeternetes Handbook | 0.01 / 0.2 | 16 MiB / 64 MiB | none |

Most of the limit of Sheeternetes Calc is LibreOffice (1 CPU, 1536 MiB), which you
can lower with `resources`. With the sample cluster open, LibreOffice used 110 to
155 MiB of memory in our runs.

### Get cozypkg

Linux, amd64. For arm64, replace `amd64` in all names:

```sh
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-linux-amd64.tar.gz
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-checksums.txt
sha256sum --check --ignore-missing cozypkg-checksums.txt
tar -xzf cozypkg-linux-amd64.tar.gz cozypkg
sudo install cozypkg /usr/local/bin/
```

`sha256sum` prints `cozypkg-linux-amd64.tar.gz: OK`.

macOS, Apple silicon. For Intel, replace `arm64` with `amd64`:

```sh
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-darwin-arm64.tar.gz
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-checksums.txt
shasum -a 256 --check --ignore-missing cozypkg-checksums.txt
tar -xzf cozypkg-darwin-arm64.tar.gz cozypkg
sudo install cozypkg /usr/local/bin/
```

### Administrator: connect the catalog

The catalog is one repository, published as one signed OCI artifact whose tag is
its version. `tap` registers it, and `add` puts its applications into the
catalog of every tenant:

```sh
cozypkg tap oci://ghcr.io/sncfoundation/sheeternetes/catalog:v0.0.0.0.0.10
cozypkg add sncf.sheeternetes
```

To have `tap` check the signature first (with cosign installed), name who signed it:

```sh
cozypkg tap oci://ghcr.io/sncfoundation/sheeternetes/catalog:v0.0.0.0.0.10 \
  --certificate-identity 'https://github.com/sncfoundation/sheeternetes/.github/workflows/publish.yml@refs/heads/master' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com'
```

`add` asks which variant to install. There is only one, so press Enter:

```
PackageSource: sncf.sheeternetes
Available variants:
  1. default
Select variant [1]:
```

Without a terminal, this manifest does the same as `add`:

```yaml
apiVersion: cozystack.io/v1alpha1
kind: Package
metadata:
  name: sncf.sheeternetes
spec:
  variant: default
```

The catalog is ready when the package is, and the second command lists five applications:

```sh
kubectl get package sncf.sheeternetes
kubectl get applicationdefinitions | grep sheeternetes
```

### Tenant: order

In the dashboard, open the category **Sheet-Native Computing**, choose an
application, give it a name and create it. Every setting has a default.

The same as a manifest, for a tenant called `example`:

```yaml
apiVersion: apps.cozystack.io/v1alpha1
kind: SheeternetesCalc
metadata:
  name: demo
  namespace: tenant-example
```

The names of the resources are the name of the application and the name of the
order, here `sheeternetes-calc-demo`. Wait for it, take the VNC password, and
open Calc:

```sh
kubectl -n tenant-example wait deployment/sheeternetes-calc-demo --for=condition=Available --timeout=10m
kubectl -n tenant-example get secret sheeternetes-calc-demo-sheet -o jsonpath='{.data.vncPassword}' | base64 -d; echo
kubectl -n tenant-example port-forward service/sheeternetes-calc-demo 6080:80
```

Open <http://localhost:6080/> and enter the password. The workbook has a Lab
tab that says what to type where. For an address of its own, set `host` to a
name that leads to the ingress of the cluster; noVNC asks for the same password
there.

`kubectl` reaches the cluster in the workbook through the API facade:

```sh
kubectl -n tenant-example get secret sheeternetes-calc-demo-kubeconfig -o jsonpath='{.data.kubeconfig}' | base64 -d > calc.kubeconfig
kubectl -n tenant-example port-forward service/sheeternetes-calc-demo-api 6443 &
kubectl --kubeconfig calc.kubeconfig get pods
```

The other applications are ordered the same way, with the kinds `Sheeternetes`,
`SheeternetesLab`, `SheeternetesHandbook` and `SheeternetesWorkbench`; their
settings are in the [handbook](https://sncfoundation.github.io/sheeternetes/handbook/install-in-cozystack.html).

### Update and remove

To update, the administrator runs `cozypkg tap` with the new version. The
applications that run are updated too.

A tenant deletes an order in the dashboard, or with

```sh
kubectl -n tenant-example delete sheeternetescalcs.apps.cozystack.io demo
```

The objects of the order go with it, except the volume of a Calc workbook with
`persistence.enabled`: the chart marks it to be kept, so that deleting an order
does not delete a cluster. Delete it yourself when you no longer need it:

```sh
kubectl -n tenant-example delete pvc sheeternetes-calc-demo-data
```

The administrator removes the catalog when all orders are gone:

```sh
cozypkg del sncf.sheeternetes
cozypkg untap sncf.sheeternetes
```

## On any Kubernetes

The applications are also published as Helm charts, with the images of the
release. Helm needs a three-part version, so release v0.0.0.0.0.10 is chart
version 0.0.10. They need Helm 3.8 or later and one namespace, and no other
rights:

```bash
helm install sheeternetes-calc oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes-calc --version 0.0.10 \
  --namespace sheeternetes --create-namespace --wait --timeout 10m
kubectl -n sheeternetes get secret sheeternetes-calc-sheet -o jsonpath='{.data.vncPassword}' | base64 -d; echo
kubectl -n sheeternetes port-forward service/sheeternetes-calc 6080:80
```

Open <http://localhost:6080/> and enter the password. The others install the same
way, and their services have the names of the releases:

```bash
helm install sheeternetes oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes --version 0.0.10 --namespace sheeternetes --create-namespace --wait
helm install sheeternetes-lab oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes-lab --version 0.0.10 --namespace sheeternetes --create-namespace --wait
helm install sheeternetes-handbook oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes-handbook --version 0.0.10 --namespace sheeternetes --create-namespace --wait
```

`helm show values oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes-calc --version 0.0.10`
lists the settings. The Workbench is not published as a chart: install its parts.

## On your own computer

Sheeternetes itself runs on a Google Sheet, with `kubelet.sh` on any machine
with Docker, as the [Quickstart](README.md#quickstart) describes.

Sheeternetes Calc runs on a Linux desktop with LibreOffice, from
[sheeternetes-onprem](https://github.com/sncfoundation/sheeternetes-onprem). On
Debian or Ubuntu, the LibreOffice of the distribution brings the UNO module for
the system Python:

```sh
sudo apt install libreoffice-calc python3-uno python3-odf python3-openpyxl
git clone https://github.com/sncfoundation/sheeternetes-onprem
cd sheeternetes-onprem
WORKBOOK=cluster.ods python3 -c 'import apiserver; apiserver._wb()'
soffice --calc --norestore '--accept=socket,host=127.0.0.1,port=2002;urp;' cluster.ods &
WORKBOOK=uno:cluster.ods TOKEN=secret python3 apiserver.py
```

The third command lays out an empty workbook, LibreOffice opens it, and the
apiserver serves it on port 8787. Nodes join with `kubelet.sh` of the same
repository, and `skctl` drives the cluster, as its README describes.

## When it does not work

**noVNC says `New connection has been rejected with reason: Authentication failure`.**
The password is the `vncPassword` of the Secret `<release>-sheet`, eight characters:

```sh
kubectl -n tenant-example get secret sheeternetes-calc-demo-sheet -o jsonpath='{.data.vncPassword}' | base64 -d; echo
```

**The apiserver answers 503 with `unavailable: LibreOffice does not answer`.**
LibreOffice is still starting, or its container is restarting. Each request
waits two seconds for it, and the readiness probe `/healthz` keeps the
apiserver out of the Service until LibreOffice answers again; the apiserver
itself needs no restart. Look at both containers:

```sh
kubectl -n tenant-example logs deployment/sheeternetes-calc-demo -c libreoffice --tail=20
kubectl -n tenant-example logs deployment/sheeternetes-calc-demo -c apiserver --tail=20
```

**A shortcut that switches sheets (Ctrl+PageUp, Ctrl+PageDown) lands on the
wrong sheet.** Through VNC these keys did not reach LibreOffice reliably in our
tests. Click the sheet tabs at the bottom, or type a cell such as
`$Deployments.C2` into the Name Box left of the formula bar.

**The cell changed, the pods did not.** The pods follow on the next heartbeat of
a kubelet. With `demoNodes: 0` and no `kubelet.sh` joined, nobody runs them: the
Nodes tab is empty. Check what the apiserver sees:

```sh
kubectl -n tenant-example port-forward service/sheeternetes-calc-demo-apiserver 8787:80 &
TOKEN=$(kubectl -n tenant-example get secret sheeternetes-calc-demo-sheet -o jsonpath='{.data.token}' | base64 -d)
curl -s "http://127.0.0.1:8787/?token=$TOKEN&kind=nodes"
```

**`helm install` from `oci://ghcr.io/...` says `unauthorized` or `denied`.** A
chart that is not public yet refuses anonymous pulls. This is fixed on our side:
please [open an issue](https://github.com/sncfoundation/sheeternetes/issues).

**You wanted Collabora Online or a ready-made KasmVNC LibreOffice image
instead.** Under the pod security that Cozystack tenants have (non-root, no
capabilities), `lscr.io/linuxserver/libreoffice` stopped at start as uid 1000,
and `collabora/code` stopped with `Failed to spawn coolforkit` unless its jails
were switched off. The reasons for the image this application uses are in its
[README](marketplace/repos/sheeternetes/packages/apps/sheeternetes-calc/README.md#why-this-browser-libreoffice).
