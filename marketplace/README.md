[Русская версия](README.ru.md)

# Sheeternetes: a pluggable catalog for Cozystack

Sheeternetes is a container orchestrator whose control plane is a Google Sheet.
This directory makes it an external application of Cozystack: a catalog that a
platform administrator connects with `cozypkg`, after which a tenant orders
Sheeternetes, its labs and its handbook from the dashboard like any other
application.

The catalog follows the `cozymarketplace` design of `cozystack/community`
(`design-proposals/cozymarketplace` and `-supplementary`) and the catalog of
Forgotten Systems (`tym83/paleocomputing`), and invents nothing on top of them.

## What is here

```
index/sheeternetes.yaml   the meta-index entry
repos/sheeternetes        the one catalog repository
  packages/sources        PackageSource sncf.sheeternetes
  packages/apps           sheeternetes, sheeternetes-lab, sheeternetes-handbook, sheeternetes-workbench
  packages/system         sheeternetes-rd: the ApplicationDefinitions, generated
tools/                    gen-appdefs.py, check.py, pin-images.py
```

## How Sheeternetes is installed, and why this way

A Sheeternetes cluster is not a set of controllers for an existing Kubernetes,
and it is not a Kubernetes of its own: its state and its control loop live in a
spreadsheet, outside every cluster. What a cluster can host is everything that
talks to that spreadsheet. So the `sheeternetes` application is the case of an
**external backend** in the catalog's terms: the credentials of the Sheet come
from a Secret the user names, and nothing secret goes through the form.

It installs, in the tenant namespace:

* **the control plane, in demo mode only.** `mode: demo` runs the real `Code.gs`
  on an in-memory Sheet (`hack/local-apiserver.js`, the harness CI already
  trusts), with a token the chart generates, and `demoNodes` simulated kubelets
  (`hack/fake-kubelet.js`) that report every pod they are given as Running. It
  is the whole loop without a Google account. Its state lives in memory: a
  restart begins with a fresh Sheet, which the kubelets refill on their next
  heartbeat. In `mode: google` none of this is rendered: the control plane is
  your Sheet, reached through the Secret `sheetSecret` with the keys `url` and
  `token`.
* **the Kubernetes API facade** (`facade: true`), so that `kubectl` and `k9s`
  drive the Sheet. It serves HTTPS with a token; the kubeconfig is in the Secret
  `<release>-kubeconfig`, for `kubectl port-forward svc/<release>-api 6443`.
* **the Virtual Kubelet**, when `virtualKubelet.cluster` names a Kubernetes
  application of the same tenant. It registers the Sheet as one node of that
  cluster. The pod runs in the tenant namespace, where the control plane of the
  tenant Kubernetes also runs, and reaches its API through the Secret
  `kubernetes-<cluster>-admin-kubeconfig`, key `super-admin.svc`, which is how
  the platform's own addons of that cluster reach it.

Real `kubelet.sh` hosts are not part of the catalog: they need Docker on a
machine, which a tenant pod is not. They join a Google-mode cluster the way the
main README describes, wherever they run.

One repository is enough. Nothing here needs cluster-level trust: every pod is
unprivileged, runs as non-root with a read-only root and no capabilities, and
none of them uses a ServiceAccount of the management cluster.

## The five applications

| Kind | Catalog name | What it is |
| --- | --- | --- |
| `Sheeternetes` | `sheeternetes` | the orchestrator side described above |
| `SheeternetesLab` | `sheeternetes-lab` | seven browser labs and a one-off job that runs the test suites on a changed `Code.gs` |
| `SheeternetesHandbook` | `sheeternetes-handbook` | the documentation, served next to the cluster |
| `SheeternetesCalc` | `sheeternetes-calc` | a cluster whose control plane is a LibreOffice Calc workbook, with Calc in the browser ([its README](repos/sheeternetes/packages/apps/sheeternetes-calc/README.md)) |
| `SheeternetesWorkbench` | `sheeternetes-workbench` | Sheeternetes, the labs and the handbook ordered as one, with `calc: true` also Calc |

`ApplicationDefinition` is cluster-scoped, and a cluster can hold other catalogs
with their own handbook or workbench (Forgotten Systems has both). So every
name, kind and release prefix carries the project name; `check.py` fails a bare
one.

### The labs

The labs run the real `Code.gs` in the browser. `web/labs/loader.js` fetches
`Code.gs`, the other `.gs` files and the harness the tests use
(`hack/sheet-mock.js`, `hack/gas-fakes.js`, `hack/formula-port.js`) and gives
them the few Node.js modules they expect; `web/labs/sim.js` adds the kubelets
and a clock that can be moved forward. Each lab in `web/labs/labs.js` is a
starting cluster, a goal, steps, and a check that reads the Sheet. Next to the
check it keeps a correct and a plausible wrong answer, and `hack/test-labs.js`
requires the check to pass on the first and fail on the second, in CI, on both
schedulers and in a decimal-comma locale.

What a browser cannot run is a changed control plane against the project's
own tests. That is the runner: `runner: true` with `patch` (files laid over the
repository tree) runs `task: test` (every `hack/test*.js`), `labs` or
`scheduler` as a one-off job and ends with `VERDICT: PASS` or a failed job.

The same labs and the handbook are on GitHub Pages: `tools/build-web.sh` builds
the site for `pages.yml` and for the `web` image the cluster serves.

### The handbook

The application description of the catalog has no field for documentation
(`ApplicationDefinition.spec.dashboard` has `description`, `icon`, `category`,
`tags`), so the handbook is a part of the environment that serves itself. Its
chapters are the sections of the main README, `INSTALL.md` and the files of `docs/`, built
by `tools/build-handbook.py` into the `web` image; nothing is copied by hand.
With `image: ""` and a `pages` list it serves its own pages on stock nginx.

### The workbench

The workbench renders a `HelmRelease` for each part, by the artifact name
`<source>-<variant>-<component>` with dots replaced by hyphens:
`sncf-sheeternetes-default-sheeternetes`, `…-sheeternetes-lab`,
`…-sheeternetes-handbook`. This is the only way of composition found in the
platform itself (the `harbor` application is built so). The standard validator
does not look into these references; `check.py` does, and shifts the prefix to
make sure the check can fail.

## Connecting the catalog

```
cozypkg tap oci://ghcr.io/sncfoundation/sheeternetes/catalog:v0.0.0.0.0.10
cozypkg add sncf.sheeternetes
```

or through the meta-index, pinned to the version of the entry:

```
cozypkg search --index index
cozypkg tap --index index sncf-sheeternetes
```

The meta-index entry has exactly the eight fields the strict parser accepts;
the entry type is in `tags`.

## Checks

```
make check        # python3 tools/check.py
```

Over a hundred checks, a part of them mutations that break the checked thing on
purpose and expect red: the meta-index and its strict parsing, `cozypkg
validate` on the tree and on its published form, the generated descriptions
against the chart schemas, every `values.yaml` against its own schema, the
workbench references, what demo and google mode render and where each secret
reference points, the pod security settings, that every image a chart names is
built by `publish.yml`, the handbook and the runner, and the lab checks.

`hack/e2e-catalog.sh` installs the `sheeternetes` chart on kind in CI: the demo
control plane schedules the samples, `kubectl` answers through the facade, and
the Virtual Kubelet, given an admin kubeconfig shaped like Cozystack's, runs a
pod in the Sheet and returns its log. `tools/web-smoke.py` solves the labs in
Chromium by clicking and typing.

## Release order

1. The change goes into a branch; `gh workflow run publish.yml --ref <branch> -f tag=dev`
   pushes the images and the catalog under `dev`.
2. `tools/sandbox-e2e.sh` in a tenant: install the applications with the `dev`
   images, check the demo, the facade, the Virtual Kubelet in a tenant
   Kubernetes, the labs in a browser, the runner with a good and a broken
   change, and the uninstall.
3. Green means merge, tag, and `gh workflow run publish.yml --ref master -f tag=vX.Y.Z`:
   the release pins every chart image to that tag and its digest, checks,
   publishes and signs the catalog, and pushes the four charts other than the
   workbench to `oci://ghcr.io/sncfoundation/sheeternetes/charts` as version
   `0.0.N` of release `v0.0.0.0.0.N`; then `index/sheeternetes.yaml`, the READMEs
   and `INSTALL.md` move to the new version, and `check.py` fails if one of
   them is left behind.
