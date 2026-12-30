#!/usr/bin/env python3
"""Checks of the Sheeternetes catalog for Cozystack.

The standard Cozystack validator (cozypkg validate) checks the repository
structure and the chart references of every ApplicationDefinition. It does not
know what matters for this catalog, so we check it here:

  * the meta-application (sheeternetes-workbench) orders components of this same
    repository by artifact name: a drifted name installs nothing, silently;
  * the catalog descriptions are generated from the chart schemas and must not
    fall behind them, and every values.yaml must satisfy its own schema;
  * the orchestrator chart: what demo and google mode render, where every secret
    reference points, and that no credential passes through values;
  * cluster-scoped names: every ApplicationDefinition carries the project name.

Every check that asserts something comes with a mutation: the thing being
checked is broken on purpose, and the check must turn red. A check that cannot
fail checks nothing.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

import jsonschema
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent        # marketplace/
REPO = ROOT.parent                                           # the git repository
COZYPKG = os.environ.get("COZYPKG") or shutil.which("cozypkg") or "/tmp/cozypkg"
REPOS = ["sheeternetes"]
PKG = ROOT / "repos/sheeternetes/packages"
APPS = PKG / "apps"
IMAGE_PREFIX = "ghcr.io/sncfoundation/sheeternetes/"

ok_count = 0
fail_count = 0


def report(passed: bool, text: str) -> None:
    global ok_count, fail_count
    if passed:
        ok_count += 1
        print(f"  ok   {text}")
    else:
        fail_count += 1
        print(f"  FAIL {text}")


def run(args: list[str], cwd: pathlib.Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd or ROOT, capture_output=True, text=True)


def render(chart: str, *sets: str, release: str = "t", namespace: str = "tenant-x") -> tuple[list[dict] | None, str]:
    args = ["helm", "template", release, str(APPS / chart), "--namespace", namespace]
    for s in sets:
        if s.startswith("json:"):
            args += ["--set-json", s[5:]]
        else:
            args += ["--set", s]
    r = run(args)
    if r.returncode != 0:
        return None, (r.stderr or r.stdout).strip()
    return [d for d in yaml.safe_load_all(r.stdout) if isinstance(d, dict)], ""


def artifact_name(ps: str, variant: str, component: str) -> str:
    part = lambda s: s.replace(".", "-")
    return f"{part(ps)}-{part(variant)}-{part(component)}"


def load_source() -> dict:
    files = list((PKG / "sources").glob("*.yaml"))
    assert len(files) == 1, "expected exactly one source file"
    return yaml.safe_load(files[0].read_text(encoding="utf-8"))


def declared_artifacts() -> set[str]:
    src = load_source()
    name = src["metadata"]["name"]
    return {artifact_name(name, v["name"], c["name"]) for v in src["spec"]["variants"] for c in v["components"]}


def pods_of(docs: list[dict]) -> list[tuple[str, dict]]:
    out = []
    for d in docs:
        tpl = (d.get("spec") or {}).get("template")
        if d.get("kind") in ("Deployment", "StatefulSet", "DaemonSet", "Job") and tpl:
            out.append((f"{d['kind']}/{d['metadata']['name']}", tpl.get("spec") or {}))
    return out


# ─── 1. Meta-index ──────────────────────────────────────────────────────────
def check_index() -> None:
    print("\nMeta-index")
    r = run([COZYPKG, "search", "--index", "index"])
    entries = [l for l in r.stdout.splitlines()[1:] if l.strip()]
    files = len(list((ROOT / "index").glob("*.yaml")))
    report(r.returncode == 0 and len(entries) == files, f"cozypkg reads the index, entries: {len(entries)} of {files}")
    victim = ROOT / "index/sheeternetes.yaml"
    original = victim.read_text(encoding="utf-8")
    try:
        victim.write_text(original + "kind: Orchestrator\n", encoding="utf-8")
        bad = run([COZYPKG, "search", "--index", "index"])
        report(bad.returncode != 0 or "unknown field" in (bad.stdout + bad.stderr),
               "mutation: an extra field in an index entry is rejected")
    finally:
        victim.write_text(original, encoding="utf-8")
    entry = yaml.safe_load(original)
    report(bool(entry.get("tags")), "the entry has tags (the only place for an entry type)")
    wf = (REPO / ".github/workflows/publish.yml").read_text(encoding="utf-8")
    report(entry["signing"]["identity"].endswith("/.github/workflows/publish.yml@refs/heads/master")
           and "refs/heads/master" in wf,
           "the signing identity is publish.yml on master, the only ref a release runs from")
    report(entry["ociRef"].startswith("oci://" + IMAGE_PREFIX) and IMAGE_PREFIX.rstrip("/") + "/catalog" in entry["ociRef"],
           f"the entry points at the published catalog artifact ({entry['ociRef']})")


# ─── 2. Standard validator ──────────────────────────────────────────────────
def validator_errors(path: str) -> tuple[bool, str]:
    r = run([COZYPKG, "validate", path])
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else (r.stderr.strip() or "(empty)")
    errs = re.search(r"(\d+) error", tail)
    return bool(errs) and errs.group(1) == "0", tail


def check_validate() -> None:
    print("\nCozystack validator")
    for repo in REPOS:
        good, tail = validator_errors(f"repos/{repo}")
        report(good, f"repos/{repo}: {tail}")
        # only packages/ reaches the artifact, so the published form is checked too
        good, tail = validator_errors(f"repos/{repo}/packages")
        report(good, f"repos/{repo} in published form: {tail}")

    src = PKG / "sources/sheeternetes.yaml"
    moved = ROOT / "repos/sheeternetes/sources-moved-for-test.yaml"
    try:
        src.rename(moved)
        bad = run([COZYPKG, "validate", "repos/sheeternetes/packages"])
        report("no-packagesource" in bad.stdout, "mutation: a source manifest outside packages/ breaks the published form")
    finally:
        moved.rename(src)

    victim = PKG / "system/sheeternetes-rd/cozyrds/sheeternetes-lab.yaml"
    original = victim.read_text(encoding="utf-8")
    try:
        victim.write_text(original.replace("sncf-sheeternetes-default-sheeternetes-lab", "nonsense-does-not-exist"), encoding="utf-8")
        bad = run([COZYPKG, "validate", "repos/sheeternetes"])
        report("appdef-dangling" in bad.stdout, "mutation: a broken chart reference is caught by the validator")
    finally:
        victim.write_text(original, encoding="utf-8")

    r = run([COZYPKG, "validate", "repos/sheeternetes"])
    report("(privileged)" not in r.stdout, "no component asks for cluster-level trust")


# ─── 3. Catalog descriptions and schemas ────────────────────────────────────
def check_generated() -> None:
    print("\nCatalog application descriptions")
    rd = PKG / "system/sheeternetes-rd"
    before = {p.name: p.read_text(encoding="utf-8") for p in (rd / "cozyrds").glob("*.yaml")}
    r = run([sys.executable, "tools/gen-appdefs.py", str(rd)])
    after = {p.name: p.read_text(encoding="utf-8") for p in (rd / "cozyrds").glob("*.yaml")}
    report(r.returncode == 0 and before == after, "the generated catalog descriptions match the tree")
    spec = yaml.safe_load((rd / "appdefs.yaml").read_text(encoding="utf-8"))
    for app in spec["apps"]:
        doc = yaml.safe_load((rd / "cozyrds" / f"{app['component']}.yaml").read_text(encoding="utf-8"))
        in_catalog = json.loads(doc["spec"]["application"]["openAPISchema"])
        in_chart = json.loads((PKG / app["chartPath"] / "values.schema.json").read_text(encoding="utf-8"))
        report(in_catalog == in_chart, f"{app['component']}: catalog schema is the chart schema")
        keys = {k[1] for k in app["dashboard"].get("keysOrder", []) if len(k) == 2 and k[0] == "spec"}
        report(keys <= set(in_chart["properties"]), f"{app['component']}: the form orders only fields the schema has")


def check_names() -> None:
    """ApplicationDefinition is cluster-scoped: a bare `handbook` collides with other catalogs."""
    print("\nCluster-scoped names")
    def bad_names(docs):
        return [d["metadata"]["name"] for d in docs
                if not (d["metadata"]["name"].startswith("sheeternetes")
                        and d["spec"]["application"]["kind"].startswith("Sheeternetes")
                        and d["spec"]["release"]["prefix"].startswith("sheeternetes-"))]
    docs = [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted((PKG / "system/sheeternetes-rd/cozyrds").glob("*.yaml"))]
    report(len(docs) == 5 and not bad_names(docs), f"all {len(docs)} catalog entries carry the project name: {[d['metadata']['name'] for d in docs]}")
    probe = json.loads(json.dumps(docs[0]))
    probe["metadata"]["name"] = "handbook"
    report(bad_names([probe]) == ["handbook"], "negative control: a bare name is recognized")
    prefixes = [d["spec"]["release"]["prefix"] for d in docs]
    report(len(set(prefixes)) == len(prefixes), "every application has its own release prefix")


def check_values_vs_schema() -> None:
    print("\nValues against their schemas")
    for chart in sorted(APPS.iterdir()):
        schema = json.loads((chart / "values.schema.json").read_text(encoding="utf-8"))
        values = yaml.safe_load((chart / "values.yaml").read_text(encoding="utf-8")) or {}
        try:
            jsonschema.validate(values, schema)
            report(True, f"{chart.name}: values.yaml satisfies values.schema.json")
        except jsonschema.ValidationError as e:
            report(False, f"{chart.name}: values.yaml breaks its schema: {e.message}")
        report(schema.get("additionalProperties") is not False, f"{chart.name}: schema root is open for the engine's keys")
        missing = sorted(set(values) - set(schema.get("properties", {})))
        report(not missing, f"{chart.name}: every value has a schema entry" + (f"; missing: {missing}" if missing else ""))
    # Mutation: a value of the wrong type must be refused by Helm through the schema.
    _, err = render("sheeternetes", "mode=cloud")
    report("mode" in err, "mutation: an unknown mode is refused by the schema")
    _, err = render("sheeternetes", "demoNodes=9")
    report("demoNodes" in err, "mutation: more than eight demo nodes is refused")
    probe = {"type": "object", "properties": {"x": {"type": "integer"}}}
    try:
        jsonschema.validate({"x": "1"}, probe); caught = False
    except jsonschema.ValidationError:
        caught = True
    report(caught, "negative control: the validator rejects a value of the wrong type")


def check_components_declared_twice() -> None:
    print("\nCatalog and source agree")
    declared = {c["name"] for v in load_source()["spec"]["variants"] for c in v["components"]}
    spec = yaml.safe_load((PKG / "system/sheeternetes-rd/appdefs.yaml").read_text(encoding="utf-8"))
    for app in spec["apps"]:
        report(app["component"] in declared, f"{app['component']} is declared both in the catalog and in the source")
    installed = [c["name"] for v in load_source()["spec"]["variants"] for c in v["components"] if c.get("install")]
    report(installed == ["sheeternetes-rd"], "only the catalog entries are installed on connection; applications wait for the user")


# ─── 4. Meta-application ────────────────────────────────────────────────────
def workbench_refs(*sets: str) -> tuple[set[str] | None, list[dict]]:
    docs, _ = render("sheeternetes-workbench", *sets, release="sheeternetes-workbench-demo")
    if docs is None:
        return None, []
    hrs = [d for d in docs if d.get("kind") == "HelmRelease"]
    return {h["spec"]["chartRef"]["name"] for h in hrs}, hrs


def check_metaapp() -> None:
    print("\nMeta-application (workbench)")
    declared = declared_artifacts()
    refs, hrs = workbench_refs()
    report(refs is not None and len(refs) == 3, f"the workbench orders {len(refs or [])} parts")
    report(bool(refs) and refs <= declared, "all its references lead to components of this same repository")
    broken, _ = workbench_refs("artifactPrefix=wrong-prefix")
    report(bool(broken) and not broken <= declared, "mutation: a shifted prefix leaves the references dangling")
    report(workbench_refs("orchestrator=false", "labs=false", "handbook=false")[0] is None, "an environment without a single part is rejected")
    report(workbench_refs("mode=google")[0] is None, "google mode without a Secret is rejected before anything is ordered")
    report(not any("sharding.fluxcd.io/key" in (h["metadata"].get("labels") or {}) for h in hrs),
           "the flux shard is left to the platform's webhook")
    # Each part's values must pass that part's own schema: otherwise the child release fails after install.
    by_component = {"sncf-sheeternetes-default-" + c: c for c in ("sheeternetes", "sheeternetes-lab", "sheeternetes-handbook", "sheeternetes-calc")}
    refs4, hrs4 = workbench_refs("calc=true", "calcHost=calc.example.org")
    report(refs4 is not None and len(refs4) == 4 and "sncf-sheeternetes-default-sheeternetes-calc" in refs4,
           "calc=true adds Sheeternetes Calc as a fourth part")
    report(workbench_refs("orchestrator=false", "labs=false", "handbook=false", "calc=true")[0] is not None,
           "Calc alone is an environment")
    hrs = hrs + [h for h in hrs4 if h["metadata"]["name"].endswith("-calc")]
    for h in hrs:
        comp = by_component.get(h["spec"]["chartRef"]["name"])
        schema = json.loads((APPS / comp / "values.schema.json").read_text(encoding="utf-8"))
        try:
            jsonschema.validate(h["spec"]["values"], schema); good = True; msg = ""
        except jsonschema.ValidationError as e:
            good = False; msg = e.message
        report(good, f"{h['metadata']['name']}: its values pass the {comp} schema {msg}")
    _, hrs = workbench_refs("cluster=dev", "mode=google", "sheetSecret=my-sheet")
    sk = next(h for h in hrs if h["metadata"]["name"].endswith("-sk"))
    report(sk["spec"]["values"]["virtualKubelet"]["cluster"] == "dev" and sk["spec"]["values"]["sheetSecret"] == "my-sheet",
           "the cluster and the Secret reach the orchestrator part")


# ─── 5. The orchestrator ────────────────────────────────────────────────────
def secret_refs(docs: list[dict]) -> set[str]:
    out = set()
    text = json.dumps(docs)
    for m in re.finditer(r'"secretKeyRef": \{"name": "([^"]+)"', text):
        out.add(m.group(1))
    for m in re.finditer(r'"secretName": "([^"]+)"', text):
        out.add(m.group(1))
    return out


def check_orchestrator() -> None:
    print("\nOrchestrator (sheeternetes)")
    docs, err = render("sheeternetes", release="sheeternetes-demo")
    report(docs is not None, f"demo mode renders {err}")
    if not docs:
        return
    deps = {d["metadata"]["name"] for d in docs if d["kind"] == "Deployment"}
    report({"sheeternetes-demo-apiserver", "sheeternetes-demo-node-a", "sheeternetes-demo-node-b",
            "sheeternetes-demo-node-c", "sheeternetes-demo-api"} == deps, f"demo: the control plane, three kubelets and the API facade ({sorted(deps)})")
    secrets = {d["metadata"]["name"] for d in docs if d["kind"] == "Secret"}
    refs = secret_refs(docs)
    report(refs <= secrets, f"demo: every secret reference points at a Secret the chart renders ({sorted(refs)})")
    sheet = next(d for d in docs if d["kind"] == "Secret" and d["metadata"]["name"] == "sheeternetes-demo-sheet")
    report(sheet["stringData"]["url"] == "http://sheeternetes-demo-apiserver.tenant-x.svc/exec"
           and len(sheet["stringData"]["token"]) == 40 and sheet["stringData"]["token"] != "CHANGE_ME_super_secret",
           "demo: the Sheet URL is the in-namespace apiserver and the token is generated, not the one written in Code.gs")
    api = next(d for d in docs if d["metadata"]["name"] == "sheeternetes-demo-apiserver" and d["kind"] == "Deployment")
    c = api["spec"]["template"]["spec"]["containers"][0]
    report(c["command"] == ["node", "hack/local-apiserver.js"] and any(e["name"] == "TOKEN" for e in c["env"]),
           "demo: the control plane is hack/local-apiserver.js with the generated token")
    kub = [d for d in docs if d["kind"] == "Deployment" and "-node-" in d["metadata"]["name"]]
    report(all(d["spec"]["template"]["spec"]["containers"][0]["command"] == ["node", "hack/fake-kubelet.js"] for d in kub),
           "demo: the kubelets are hack/fake-kubelet.js")
    for f in ("hack/local-apiserver.js", "hack/fake-kubelet.js"):
        report((REPO / f).is_file(), f"{f} exists in the tree the image is built from")
    five, _ = render("sheeternetes", "demoNodes=5")
    report(len([d for d in five if d["kind"] == "Deployment" and "-node-" in d["metadata"]["name"]]) == 5, "demoNodes=5 renders five kubelets")

    g, _ = render("sheeternetes", "mode=google", "sheetSecret=my-sheet")
    report(g is not None and not any(d["kind"] == "Secret" and d["metadata"]["name"].endswith("-sheet") for d in g)
           and not any("-node-" in d["metadata"]["name"] or "apiserver" in d["metadata"]["name"] for d in g),
           "google mode: nothing of the demo is rendered")
    report(g is not None and (secret_refs(g) - {d["metadata"]["name"] for d in g if d["kind"] == "Secret"}) == {"my-sheet"},
           "google mode: the Sheet comes from the user's Secret and from nowhere else")
    report(render("sheeternetes", "mode=google")[0] is None, "mutation: google mode without a Secret is refused")
    schema = json.loads((APPS / "sheeternetes/values.schema.json").read_text(encoding="utf-8"))
    leaked = [k for k in json.dumps(schema).split('"') if k.lower() in ("token", "url", "password", "sheeturl", "sheettoken")]
    report(not leaked, "no credential field in the form: the token and the URL never pass through values")

    vk, _ = render("sheeternetes", "virtualKubelet.cluster=dev", release="sheeternetes-demo")
    vkd = next((d for d in vk if d["kind"] == "Deployment" and d["metadata"]["name"].endswith("-vk")), None)
    report(vkd is not None, "a cluster name renders the Virtual Kubelet")
    if vkd:
        spec = vkd["spec"]["template"]["spec"]
        vol = spec["volumes"][0]["secret"]
        report(vol["secretName"] == "kubernetes-dev-admin-kubeconfig" and vol["items"][0]["key"] == "super-admin.svc",
               "the Virtual Kubelet uses the tenant cluster's admin kubeconfig, key super-admin.svc, as the platform's addons do")
        args = spec["containers"][0]["args"]
        report("--kubeconfig=/etc/tenant/super-admin.svc" in args and "--nodename=sheet" in args, f"its arguments: {args}")
        report(vkd["spec"]["replicas"] == 1 and vkd["spec"]["strategy"]["type"] == "Recreate",
               "one virtual node per Sheet, never two at once")
    report(not any(d["metadata"]["name"].endswith("-vk") for d in docs), "without a cluster name there is no Virtual Kubelet")


def check_pods() -> None:
    print("\nPods")
    sets = {"sheeternetes": ["virtualKubelet.cluster=dev"], "sheeternetes-lab": ["runner=true"],
            "sheeternetes-handbook": [], "sheeternetes-workbench": [], "sheeternetes-calc": ["persistence.enabled=true"]}
    for chart, s in sets.items():
        docs, err = render(chart, *s)
        if docs is None:
            report(False, f"{chart}: does not render: {err}"); continue
        for name, pod in pods_of(docs):
            sc = pod.get("securityContext") or {}
            report(sc.get("runAsNonRoot") is True, f"{chart} {name}: runs as non-root")
            report((sc.get("seccompProfile") or {}).get("type") == "RuntimeDefault",
                   f"{chart} {name}: RuntimeDefault seccomp profile (PodSecurity restricted)")
            for c in pod.get("containers", []) + pod.get("initContainers", []):
                csc = c.get("securityContext") or {}
                report(csc.get("allowPrivilegeEscalation") is False and (csc.get("capabilities") or {}).get("drop") == ["ALL"],
                       f"{chart} {name}/{c['name']}: no privilege escalation, no capabilities")
                report(c["image"].startswith(IMAGE_PREFIX) or c["image"].startswith("nginxinc/nginx-unprivileged"),
                       f"{chart} {name}/{c['name']}: image from this project ({c['image']})")
            if pod.get("serviceAccountName") not in (None, "default"):
                report(False, f"{chart} {name}: has its own ServiceAccount; it needs policy.cozystack.io/allow-to-apiserver")


def built_images() -> set[str]:
    wf = yaml.safe_load((REPO / ".github/workflows/publish.yml").read_text(encoding="utf-8"))
    return {i["name"] for i in wf["jobs"]["images"]["strategy"]["matrix"]["image"]}


def check_images() -> None:
    print("\nImages")
    built = built_images()
    used = set()
    for vf in APPS.glob("*/values.yaml"):
        for m in re.finditer(re.escape(IMAGE_PREFIX) + r"([a-z0-9-]+):", vf.read_text(encoding="utf-8")):
            used.add(m.group(1))
    report(used and used <= built, f"every image the charts use is built and signed by publish.yml ({sorted(used)})")
    report(not (used | {"bogus"}) <= built, "negative control: an image that nobody builds is recognized")
    wf = (REPO / ".github/workflows/publish.yml").read_text(encoding="utf-8")
    report("tools/pin-images.py" in wf, "a release pins the chart images to the release tag and digest")
    r = run([sys.executable, "tools/pin-images.py", "--check-dev"])
    report(r.returncode == 0, "in the tree every project image points at dev, the tag the sandbox builds" + (f": {r.stdout.strip()}" if r.returncode else ""))
    cf = (REPO / "deploy/Containerfile.web").read_text(encoding="utf-8")
    report("worker_processes 1;" in cf, "the serving image pins one nginx worker, not one per node core")


# ─── 5b. Sheeternetes Calc ──────────────────────────────────────────────────
CALC_URL = "uno:/data/cluster.ods"


def calc_writers(docs: list[dict]) -> list[str]:
    """Who writes the workbook file. One writer is the design: LibreOffice holds the
    document, the apiserver reaches it over UNO (WORKBOOK=uno:...). An apiserver with a
    file backend over the same volume is a second writer, and the two lose each other's
    updates."""
    out = []
    for name, pod in pods_of(docs):
        for c in pod.get("containers", []):
            env = {e["name"]: e.get("value") for e in c.get("env", [])}
            mounts = {m["mountPath"] for m in c.get("volumeMounts", [])}
            if c["name"] == "libreoffice" and "/data" in mounts:
                out.append(f"{name}/libreoffice")
            if "WORKBOOK" in env and not str(env["WORKBOOK"]).startswith("uno:") and "/data" in mounts:
                out.append(f"{name}/{c['name']} (file backend {env['WORKBOOK']})")
    return out


def check_calc() -> None:
    print("\nSheeternetes Calc")
    docs, err = render("sheeternetes-calc", release="sheeternetes-calc-demo")
    report(docs is not None, f"renders with the defaults {err}")
    if not docs:
        return
    deps = {d["metadata"]["name"]: d for d in docs if d["kind"] == "Deployment"}
    report(set(deps) == {"sheeternetes-calc-demo", "sheeternetes-calc-demo-api", "sheeternetes-calc-demo-node-a",
                         "sheeternetes-calc-demo-node-b", "sheeternetes-calc-demo-node-c"},
           f"the Calc pod, the API facade and three simulated kubelets ({sorted(deps)})")
    calc = deps["sheeternetes-calc-demo"]
    pod = calc["spec"]["template"]["spec"]
    names = [c["name"] for c in pod["containers"]]
    report(names == ["libreoffice", "novnc", "apiserver"] and [c["name"] for c in pod["initContainers"]] == ["seed"],
           f"one pod around one document: {names}, seeded by an init container")
    report(calc["spec"]["replicas"] == 1 and calc["spec"]["strategy"]["type"] == "Recreate",
           "one replica and Recreate: never two LibreOffice processes on one workbook")
    api = next(c for c in pod["containers"] if c["name"] == "apiserver")
    env = {e["name"]: e.get("value") for e in api["env"]}
    report(env.get("WORKBOOK") == CALC_URL and "host=127.0.0.1" in env.get("UNO_CONNECT", ""),
           f"the apiserver writes into the open document over UNO on the loopback ({env.get('WORKBOOK')})")
    report(calc_writers(docs) == ["Deployment/sheeternetes-calc-demo/libreoffice"],
           "LibreOffice is the only writer of the workbook file")
    probe = json.loads(json.dumps(docs))
    for d in probe:
        for c in ((d.get("spec") or {}).get("template") or {}).get("spec", {}).get("containers", []):
            for e in c.get("env", []):
                if e["name"] == "WORKBOOK":
                    e["value"] = "/data/cluster.ods"
    report(len(calc_writers(probe)) == 2, "negative control: an apiserver with a file backend on the same volume is a second writer")
    desktop = (REPO / "deploy/calc/desktop.sh").read_text(encoding="utf-8")
    report("host=127.0.0.1,port=$UNO_PORT" in desktop and "-localhost=1" in desktop,
           "UNO and VNC listen on 127.0.0.1 only: other pods reach the cluster through the apiserver and noVNC")
    report(all(c["securityContext"].get("readOnlyRootFilesystem") is True for c in pod["containers"] + pod["initContainers"]),
           "every container of the Calc pod has a read-only root")
    vol = next(v for v in pod["volumes"] if v["name"] == "data")
    report("emptyDir" in vol and not any(d["kind"] == "PersistentVolumeClaim" for d in docs),
           "by default the workbook is on an emptyDir and no volume is claimed")
    pv, _ = render("sheeternetes-calc", "persistence.enabled=true", "persistence.storageClass=replicated", release="sheeternetes-calc-demo")
    pvc = next((d for d in pv or [] if d["kind"] == "PersistentVolumeClaim"), None)
    pvol = next((v for d in pv or [] if d["kind"] == "Deployment" and d["metadata"]["name"] == "sheeternetes-calc-demo"
                 for v in d["spec"]["template"]["spec"]["volumes"] if v["name"] == "data"), {})
    report(pvc is not None and pvc["spec"].get("storageClassName") == "replicated"
           and (pvol.get("persistentVolumeClaim") or {}).get("claimName") == pvc["metadata"]["name"]
           and pvc["metadata"]["annotations"].get("helm.sh/resource-policy") == "keep",
           "persistence.enabled claims a volume of the given class, mounts it, and keeps it on uninstall")
    secrets = {d["metadata"]["name"]: d for d in docs if d["kind"] == "Secret"}
    report(secret_refs(docs) <= set(secrets), f"every secret reference points at a Secret the chart renders ({sorted(secret_refs(docs))})")
    sd = secrets["sheeternetes-calc-demo-sheet"]["stringData"]
    report(sd["url"] == "http://sheeternetes-calc-demo-apiserver.tenant-x.svc/" and len(sd["token"]) == 40 and len(sd["vncPassword"]) == 8,
           "the apiserver URL is in-namespace, the token (40) and the VNC password (8, the VNC limit) are generated")
    facade = deps["sheeternetes-calc-demo-api"]["spec"]["template"]["spec"]["containers"][0]
    report("--resource-version=counter" in facade["args"], "the facade counts resourceVersions: a workbook has no Google version history")
    kub = [d for n, d in deps.items() if "-node-" in n]
    report(all(d["spec"]["template"]["spec"]["containers"][0]["command"] == ["node", "hack/fake-kubelet.js"] for d in kub),
           "the simulated kubelets are hack/fake-kubelet.js")
    none, _ = render("sheeternetes-calc", "demoNodes=0", "facade=false")
    report(none is not None and [d["metadata"]["name"] for d in none if d["kind"] == "Deployment"] == ["t"],
           "demoNodes=0 and facade=false leave only the Calc pod, for real kubelet.sh hosts")
    for bad in ("screen=big", "demoNodes=9", "persistence.size=lots", "resources.cpu=all"):
        report(render("sheeternetes-calc", bad)[0] is None, f"mutation: {bad} is refused by the schema")
    schema = json.loads((APPS / "sheeternetes-calc/values.schema.json").read_text(encoding="utf-8"))
    leaked = [k for k in json.dumps(schema).split('"') if k.lower() in ("token", "url", "password", "vncpassword")]
    report(not leaked, "no credential field in the form: the token and the VNC password are generated into a Secret")
    ingress, _ = render("sheeternetes-calc", "host=calc.example.org")
    report(any(d["kind"] == "Ingress" and d["spec"]["rules"][0]["host"] == "calc.example.org" for d in ingress or []),
           "a host renders an Ingress to the Calc page")
    cf = (REPO / "deploy/Containerfile.calc").read_text(encoding="utf-8")
    report("onprem/unostore.py" in cf and "USER 1000:1000" in cf, "the Calc image carries the UNO backend and runs as uid 1000")
    ref = (REPO / "deploy/calc/onprem.ref").read_text(encoding="utf-8").strip()
    report(re.fullmatch(r"[0-9a-f]{40}", ref) is not None, f"the on-prem apiserver is pinned to a commit ({ref[:12]})")
    seed = (REPO / "deploy/calc/seed.py").read_text(encoding="utf-8")
    smoke = (REPO / "tools/calc-smoke.py").read_text(encoding="utf-8")
    report('("Check", "of:=IF([.$B$8]=5;' in seed and "$Lab.B9" in smoke and "wrong answer" in smoke and "PASS" in smoke,
           "the Lab tab of the workbook has its check as a formula, and the browser test reads it on a wrong and on the right answer")
    for f in ("deploy/calc/desktop.sh", "deploy/calc/seed.py", "deploy/calc/registrymodifications.xcu", "deploy/calc/index.html", "tools/calc-smoke.py"):
        report((REPO / f).is_file(), f"{f} exists in the tree the image and the tests are built from")


def check_charts_for_helm() -> None:
    print("\nOCI charts for a Kubernetes without Cozystack")
    with tempfile.TemporaryDirectory() as t:
        r = run(["bash", "tools/charts.sh", "v0.0.0.0.0.9", t])
        made = sorted(pathlib.Path(p).name for p in r.stdout.split())
        report(r.returncode == 0 and made == ["sheeternetes-0.0.9.tgz", "sheeternetes-calc-0.0.9.tgz",
                                              "sheeternetes-handbook-0.0.9.tgz", "sheeternetes-lab-0.0.9.tgz"],
               f"release v0.0.0.0.0.9 packages four charts as version 0.0.9: {made}")
        r = run(["bash", "tools/charts.sh", "dev", t])
        report(r.returncode != 0, "mutation: dev is not a release and is not published as a chart")
    wf = (REPO / ".github/workflows/publish.yml").read_text(encoding="utf-8")
    report("tools/charts.sh" in wf and "helm push" in wf and "needs.source.outputs.tag != 'dev'" in wf,
           "publish.yml pushes and signs the charts on a release")


# ─── 5c. INSTALL.md ─────────────────────────────────────────────────────────
COZYPKG_RELEASE = "v1.8.1"      # the cozypkg that INSTALL.md tells strangers to download


def install_drift(text: str, release: str) -> list[str]:
    """Versions in an installation page that are not the released one. Helm charts
    carry the release as 0.0.N (charts.sh); cozypkg is the release named above."""
    n = release.rsplit(".", 1)[1]
    bad = []
    for m in re.finditer(r"\bv0\.0\.0\.0\.0\.(\d+)\b", text):
        if m.group(0) != release:
            bad.append(m.group(0))
    for m in re.finditer(r"--version ([0-9][0-9A-Za-z.+-]*)", text):
        if m.group(1) != f"0.0.{n}":
            bad.append(f"--version {m.group(1)}")
    for m in re.finditer(r"cozystack/releases/download/(v[0-9.]+)/", text):
        if m.group(1) != COZYPKG_RELEASE:
            bad.append(f"cozypkg {m.group(1)}")
    return bad


def check_install() -> None:
    print("\nINSTALL.md")
    release = yaml.safe_load((ROOT / "index/sheeternetes.yaml").read_text(encoding="utf-8"))["version"]
    en = (REPO / "INSTALL.md").read_text(encoding="utf-8")
    ru = (REPO / "INSTALL.ru.md").read_text(encoding="utf-8")
    report(not install_drift(en, release) and release in en,
           f"every version in INSTALL.md is the released one, {release}" + (f"; stale: {install_drift(en, release)}" if install_drift(en, release) else ""))
    report(not install_drift(ru, release), "INSTALL.ru.md names no other version" + (f"; stale: {install_drift(ru, release)}" if install_drift(ru, release) else ""))
    others = {f: (REPO / f).read_text(encoding="utf-8") for f in ("README.md", "marketplace/README.md", "marketplace/README.ru.md",
                                                                  "web/handbook/ru/08-install-in-cozystack.md")}
    stale = {f: [v for v in re.findall(r"catalog:(v[0-9.]+)", t) if v != release] for f, t in others.items()}
    report(not any(stale.values()), "the catalog version in the READMEs is the released one" + (f"; stale: {stale}" if any(stale.values()) else ""))
    one = f"cozypkg tap oci://ghcr.io/sncfoundation/sheeternetes/catalog:{release}\nhelm install x oci://x --version 0.0.{release.rsplit('.', 1)[1]}\n"
    report(not install_drift(one, release), "control: a page with the released versions passes")
    report(install_drift(one.replace(release, "v0.0.0.0.0.1"), release) == ["v0.0.0.0.0.1"],
           "negative control: a stale release is recognized")
    report(install_drift(one.replace("--version 0.0.", "--version 0.1."), release) != [],
           "negative control: a stale chart version is recognized")
    report(install_drift(one + "https://github.com/cozystack/cozystack/releases/download/v1.7.0/cozypkg-linux-amd64.tar.gz\n", release) == ["cozypkg v1.7.0"],
           f"negative control: a cozypkg other than {COZYPKG_RELEASE} is recognized")
    for want in ("## What you will get", "## In Cozystack", "## On any Kubernetes", "## On your own computer", "## When it does not work"):
        report(want in en, f"INSTALL.md has the section {want[3:]!r}")
    for word in ("<version>", ":latest", "tenant-netes", "tenant-tainted", "workshop"):
        report(word not in en, f"INSTALL.md has no {word!r}")
    readme_top = "\n".join((REPO / "README.md").read_text(encoding="utf-8").splitlines()[:40])
    report("(INSTALL.md)" in readme_top, "README.md links INSTALL.md near the top")
    report("INSTALL.md" in (REPO / "tools/build-handbook.py").read_text(encoding="utf-8"), "the handbook has INSTALL.md as a chapter")
    report("INSTALL.md" in ru and "TODO ru" not in ru, "INSTALL.ru.md is translated and links the English page")
    for want in ("## Что вы получите", "## В Cozystack", "## В любом Kubernetes", "## На своём компьютере", "## Если не работает"):
        report(want in ru, f"INSTALL.ru.md has the section {want[3:]!r}")


# ─── 6. Handbook and labs charts ────────────────────────────────────────────
def check_handbook() -> None:
    print("\nHandbook")
    body = "first line\nsecond line\n<tag> & \"quotes\"\n"
    docs, _ = render("sheeternetes-handbook", "image=", f'json:pages={json.dumps([{"name": "p1", "title": "Chapter <1>", "body": body}])}')
    cm = next((d for d in docs or [] if d.get("kind") == "ConfigMap" and d["metadata"]["name"].endswith("-pages")), None)
    report(cm is not None, "pages are assembled into a ConfigMap when there is no image")
    if cm:
        page = cm["data"]["p1.html"]
        report("first line\nsecond line" in page, "line breaks survived packing into YAML")
        report("&lt;tag&gt;" in page and "<tag>" not in page, "markup in the text is escaped, not executed")
    report(render("sheeternetes-handbook", "image=")[0] is None, "mutation: a handbook without an image and without pages is refused")
    docs, _ = render("sheeternetes-handbook")
    dep = next(d for d in docs if d["kind"] == "Deployment")
    report(dep["spec"]["template"]["spec"]["containers"][0]["image"].startswith(IMAGE_PREFIX + "web:"),
           "by default the handbook is the built one from the project's web image")
    nginx = next((d for d in (render("sheeternetes-handbook", "image=", 'json:pages=[{"name":"p","title":"P","body":"t"}]')[0] or [])
                  if d.get("kind") == "ConfigMap" and d["metadata"]["name"].endswith("-nginx")), None)
    report(nginx is not None and "worker_processes 1;" in nginx["data"]["nginx.conf"], "stock nginx gets one worker, not one per node core")


def check_lab() -> None:
    print("\nLabs (sheeternetes-lab)")
    docs, _ = render("sheeternetes-lab")
    kinds = sorted(d["kind"] for d in docs)
    report(kinds == ["Deployment", "Service"], f"by default only the web part: {kinds}")
    patch = json.dumps([{"path": "Code.gs", "content": "const X = 1;\n  indented: yes\n"}])
    docs, _ = render("sheeternetes-lab", "runner=true", "web=false", f"json:patch={patch}")
    job = next((d for d in docs or [] if d["kind"] == "Job"), None)
    cm = next((d for d in docs or [] if d["kind"] == "ConfigMap"), None)
    report(job is not None and cm is not None and cm["data"]["f0"] == "const X = 1;\n  indented: yes\n",
           "the runner carries the learner's file byte for byte")
    if job:
        report(job["spec"]["backoffLimit"] == 0 and job["spec"].get("activeDeadlineSeconds"), "the verdict job runs once and has a deadline")
    for bad in ("../etc/passwd", "/etc/passwd", "a/../../b"):
        p = json.dumps([{"path": bad, "content": "x"}])
        report(render("sheeternetes-lab", "runner=true", f"json:patch={p}")[0] is None, f"mutation: the path {bad} is refused")
    report(render("sheeternetes-lab", "web=false")[0] is None, "a lab with neither web nor runner is refused")
    r = run(["node", "hack/test-labs.js"], cwd=REPO)
    tail = (r.stdout.strip().splitlines() or ["-"])[-1]
    report(r.returncode == 0, f"every lab check passes on the correct answer and fails on a wrong one ({tail})")


# ─── 7. What the artifact carries ───────────────────────────────────────────
def check_artifact_contents() -> None:
    print("\nCatalog artifact contents")
    if not shutil.which("flux"):
        report(not os.environ.get("CI"), "flux is not installed; the artifact check runs in CI (publish.yml)")
        return
    want = set()
    for dp, _, fs in os.walk(PKG, followlinks=True):
        for f in fs:
            want.add(str((pathlib.Path(dp) / f).relative_to(PKG.parent)))
    with tempfile.TemporaryDirectory() as t:
        art = pathlib.Path(t) / "a.tgz"
        r = run(["flux", "build", "artifact", "--path", str(PKG.parent), "--output", str(art)])
        if r.returncode != 0:
            report(False, f"flux build artifact failed: {r.stderr.strip()}"); return
        with tarfile.open(art) as tf:
            have = {m.name for m in tf.getmembers() if m.isfile()}
    lost = sorted(want - have)
    report(not lost, "the artifact has every file of the tree" + (f"; missing: {lost[:5]}" if lost else ""))
    links = [str(p) for p in PKG.rglob("*") if p.is_symlink()]
    report(not links, "no symlinks in the tree (flux would not pack them)")


def check_wait_strategy() -> None:
    """An application that renders HelmReleases must not wait for them (poller holds a helm-controller worker)."""
    print("\nWait strategy")
    def renders_releases(component):
        return any("kind: HelmRelease" in t.read_text(encoding="utf-8")
                   for t in (PKG / "apps" / component / "templates").glob("*"))
    def waiting(docs):
        return [d["metadata"]["name"] for d in docs
                if renders_releases(d["metadata"]["name"]) and d["spec"]["release"].get("waitStrategy") != "legacy"]
    docs = [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(PKG.glob("system/*-rd/cozyrds/*.yaml"))]
    parents = [d["metadata"]["name"] for d in docs if renders_releases(d["metadata"]["name"])]
    report(bool(parents) and not waiting(docs), f"applications that render HelmReleases use waitStrategy legacy: {parents}")
    probe = json.loads(json.dumps(next(d for d in docs if d["metadata"]["name"] in parents)))
    probe["spec"]["release"].pop("waitStrategy", None)
    report(waiting([probe]) == [probe["metadata"]["name"]], "negative control: a parent without waitStrategy is recognized")


def main() -> None:
    print("Checks of the Sheeternetes catalog")
    check_index()
    check_validate()
    check_generated()
    check_wait_strategy()
    check_names()
    check_values_vs_schema()
    check_components_declared_twice()
    check_metaapp()
    check_orchestrator()
    check_calc()
    check_charts_for_helm()
    check_install()
    check_pods()
    check_images()
    check_handbook()
    check_lab()
    check_artifact_contents()
    print(f"\nTotal: passed {ok_count}, failed {fail_count}")
    sys.exit(1 if fail_count else 0)


if __name__ == "__main__":
    main()
