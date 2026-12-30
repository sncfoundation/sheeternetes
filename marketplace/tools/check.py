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
RD_DIR = PKG / "system/sheeternetes-rd"
TOOLS = ROOT / "tools"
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

    # cozypkg validate skips an ApplicationDefinition that contains "{{", and
    # the names a tenant sees are templates over the order's name, as in
    # Cozystack's own definitions. So the references are checked here, and the
    # validator is still shown a copy without the templates.
    def dangling() -> list[str]:
        refs = {}
        for f in sorted((PKG / "system/sheeternetes-rd/cozyrds").glob("*.yaml")):
            doc = yaml.safe_load(f.read_text(encoding="utf-8"))
            refs[f.name] = doc["spec"]["release"]["chartRef"]["name"]
        return [f"{f}: {r}" for f, r in refs.items() if r not in declared_artifacts()]
    report(not dangling(), "every ApplicationDefinition names a component of this repository")
    victim = PKG / "system/sheeternetes-rd/cozyrds/sheeternetes-lab.yaml"
    original = victim.read_text(encoding="utf-8")
    try:
        victim.write_text(original.replace("sncf-sheeternetes-default-sheeternetes-lab", "nonsense-does-not-exist"), encoding="utf-8")
        report(bool(dangling()), "mutation: a broken chart reference is caught")
        bare = yaml.safe_load(victim.read_text(encoding="utf-8"))
        for field in ("services", "ingresses", "secrets"):
            bare["spec"].pop(field, None)
        victim.write_text(yaml.safe_dump(bare, sort_keys=False, width=10**6), encoding="utf-8")
        bad = run([COZYPKG, "validate", "repos/sheeternetes"])
        report("appdef-dangling" in bad.stdout, "mutation: the validator catches it too once the templates are out")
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
    report(len(docs) == 4 and not bad_names(docs), f"all {len(docs)} catalog entries carry the project name: {[d['metadata']['name'] for d in docs]}")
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
    # A string a tenant orders is rendered into YAML that helm-controller applies
    # with its own rights: a value with a newline and "---" would add an object.
    # Every string the templates do not escape themselves needs a pattern.
    free_text = {"sheeternetes-handbook": {".title", ".pages[].title", ".pages[].body"},
                 "sheeternetes-lab": {".patch[].content"}}
    def open_strings(s: dict, path: str = "") -> list[str]:
        out = []
        if s.get("type") == "string" and not ({"pattern", "enum"} & set(s)):
            out.append(path)
        for k, v in (s.get("properties") or {}).items():
            out += open_strings(v, f"{path}.{k}")
        if isinstance(s.get("items"), dict):
            out += open_strings(s["items"], f"{path}[]")
        if isinstance(s.get("additionalProperties"), dict):
            out += open_strings(s["additionalProperties"], f"{path}.*")
        return out
    for chart in sorted(APPS.iterdir()):
        schema = json.loads((chart / "values.schema.json").read_text(encoding="utf-8"))
        loose = sorted(set(open_strings(schema)) - free_text.get(chart.name, set()))
        report(not loose, f"{chart.name}: every string value has a pattern" + (f": {loose}" if loose else ""))
    inj = "x\n---\napiVersion: v1\nkind: ConfigMap\nmetadata: {name: injected}"
    wb = json.loads((APPS / "sheeternetes-workbench/values.schema.json").read_text(encoding="utf-8"))
    refused = not jsonschema.Draft7Validator(wb).is_valid({"artifactPrefix": inj})
    report(refused, "mutation: a value that would add an object to the release is refused by the schema")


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
    # Tenant releases go to the tenant helm-controller: the shared flux of
    # cozy-fluxcd runs in the host network. Cozystack marks its own tenant
    # releases so, and where flux-shard-operator runs its webhook rewrites the
    # key to the tenant's shard (checked live: tenants became shard0).
    report(bool(hrs) and all((h["metadata"].get("labels") or {}).get("sharding.fluxcd.io/key") == "tenants" for h in hrs),
           "every part's HelmRelease carries sharding.fluxcd.io/key: tenants")
    helpers = APPS / "sheeternetes-workbench/templates/_helpers.tpl"
    original = helpers.read_text(encoding="utf-8")
    try:
        helpers.write_text(original.replace("    sharding.fluxcd.io/key: tenants\n", "", 1), encoding="utf-8")
        _, bare = workbench_refs()
    finally:
        helpers.write_text(original, encoding="utf-8")
    report(bare is not None and any("sharding.fluxcd.io/key" not in (h["metadata"].get("labels") or {}) for h in bare),
           "mutation: a part without the shard key is caught")
    # Each part's values must pass that part's own schema: otherwise the child release fails after install.
    by_component = {"sncf-sheeternetes-default-" + c: c for c in ("sheeternetes", "sheeternetes-lab", "sheeternetes-handbook")}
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
            "sheeternetes-handbook": [], "sheeternetes-workbench": []}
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


# ─── What a tenant sees ─────────────────────────────────────────────────────
# Credentials that stay hidden from the tenant: the spreadsheet access.
HIDDEN_SECRET_SUFFIXES = ("-sheet",)


def exposed(chart: str, release: str, values: dict | None = None) -> dict[str, set[str]]:
    """Services, ingresses and the tenant's Secrets a chart creates for a release."""
    sets = [f"json:{k}={json.dumps(v)}" for k, v in (values or {}).items()]
    docs, err = render(chart, *sets, release=release)
    if docs is None:
        return {"error": {err[:200]}}
    out = {"services": set(), "ingresses": set(), "secrets": set()}
    for d in docs:
        name = d["metadata"]["name"]
        if d["kind"] == "Service":
            out["services"].add(name)
        elif d["kind"] == "Ingress":
            out["ingresses"].add(name)
        elif d["kind"] == "Secret" and not name.endswith(HIDDEN_SECRET_SUFFIXES):
            out["secrets"].add(name)
    return out


def declared_shown(component: str, name: str) -> dict[str, set[str]]:
    spec = yaml.safe_load((RD_DIR / "cozyrds" / f"{component}.yaml").read_text(encoding="utf-8"))["spec"]
    return {f: {n.replace("{{ .name }}", name) for s in spec.get(f, {}).get("include", []) for n in s["resourceNames"]}
            for f in ("services", "ingresses", "secrets")}


def actual_shown(component: str, name: str) -> dict[str, set[str]]:
    prefix = {"sheeternetes": "sheeternetes-", "sheeternetes-lab": "sheeternetes-lab-",
              "sheeternetes-handbook": "sheeternetes-handbook-", "sheeternetes-workbench": "sheeternetes-workbench-"}[component]
    release = prefix + name
    if component != "sheeternetes-workbench":
        return exposed(component, release)
    docs, err = render(component, release=release)
    total = {"services": set(), "ingresses": set(), "secrets": set()}
    for hr in [d for d in (docs or []) if d.get("kind") == "HelmRelease"]:
        part = hr["spec"]["chartRef"]["name"].removeprefix("sncf-sheeternetes-default-")
        for f, names in exposed(part, hr["metadata"]["name"], hr["spec"].get("values")).items():
            total.setdefault(f, set()).update(names)
    return total


def check_tenant_view() -> None:
    print("\nWhat a tenant sees")
    for component in ("sheeternetes", "sheeternetes-lab", "sheeternetes-handbook", "sheeternetes-workbench"):
        want, have = actual_shown(component, "demo"), declared_shown(component, "demo")
        report(want == have, f"{component} shows the tenant its services and kubeconfig, and hides the sheet credentials"
               + ("" if want == have else f": charts make {want}, the definition shows {have}"))
    victim = RD_DIR / "appdefs.yaml"
    original = victim.read_text(encoding="utf-8")
    try:
        victim.write_text(original.replace("services: [-apiserver, -api]", "services: [-apiserver]", 1), encoding="utf-8")
        run([sys.executable, str(TOOLS / "gen-appdefs.py"), str(RD_DIR)])
        spoiled = actual_shown("sheeternetes-workbench", "demo") != declared_shown("sheeternetes-workbench", "demo")
    finally:
        victim.write_text(original, encoding="utf-8")
        run([sys.executable, str(TOOLS / "gen-appdefs.py"), str(RD_DIR)])
    report(spoiled, "mutation: a service left out of the definition is caught, in the workbench too")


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
    check_tenant_view()
    check_orchestrator()
    check_pods()
    check_images()
    check_handbook()
    check_lab()
    check_artifact_contents()
    print(f"\nTotal: passed {ok_count}, failed {fail_count}")
    sys.exit(1 if fail_count else 0)


if __name__ == "__main__":
    main()
