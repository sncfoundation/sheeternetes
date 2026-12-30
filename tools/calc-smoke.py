#!/usr/bin/env python3
"""Drives the Sheeternetes Calc application the way a person does: in a browser.

The cluster workbook is open in LibreOffice Calc, and Calc is shown in the browser
through noVNC. This test opens that page in Chromium, types the VNC password, and then
works through the Lab tab of the workbook (run five pods of nginx by editing a cell):

  1. the plausible wrong answer first: 5 typed into the replicas cell of redis; the
     pods of redis follow, and the check cell of the Lab still says "not yet";
  2. the right answer: 5 typed into the replicas cell of nginx (C2); the apiserver
     must see it, the kubelets must run five pods, and the check says PASS;
  3. Ctrl+Z takes the edit back, and the cluster follows it to three pods;
  4. another Deployment is scaled through the apiserver, as kubectl does through the
     facade, and a copy of the Pods tab made in Calc lists the new rows.

Cells are read the way a person can read them: selected in Calc, copied with Ctrl+C,
and taken from the noVNC clipboard panel.

    tools/calc-smoke.py <noVNC URL> --password <VNC password> --api <apiserver URL> --token <token> [--shots <dir>]

The keys go through the VNC connection to the real LibreOffice; nothing here writes
the workbook by any other way than a person could.
"""
import argparse
import json
import pathlib
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

bad = 0


def say(ok: bool, text: str) -> None:
    global bad
    print(("  ok   " if ok else "  FAIL ") + text, flush=True)
    bad += 0 if ok else 1


def api_get(api: str, token: str, kind: str) -> list[dict]:
    q = urllib.parse.urlencode({"token": token, "kind": kind})
    with urllib.request.urlopen(f"{api}/?{q}", timeout=30) as r:
        return json.loads(r.read())["items"]


def api_post(api: str, token: str, body: dict) -> dict:
    req = urllib.request.Request(api + "/", data=json.dumps({"token": token, **body}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def num(v) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return -1


def running(api: str, token: str, dep: str) -> int:
    return len([p for p in api_get(api, token, "pods") if p.get("deployment") == dep and p.get("phase") == "Running"])


def wait(seconds: float, cond) -> float | None:
    start = time.time()
    while time.time() - start < seconds:
        try:
            if cond():
                return time.time() - start
        except Exception:
            pass
        time.sleep(1)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--password", required=True)
    ap.add_argument("--api", required=True)
    ap.add_argument("--token", required=True)
    ap.add_argument("--shots")
    ap.add_argument("--chromium", help="path to a Chromium binary (default: the one Playwright knows)")
    a = ap.parse_args()
    api = a.api.rstrip("/")
    shots = pathlib.Path(a.shots) if a.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    deps = api_get(api, a.token, "deployments")
    first, second = deps[0], deps[1]
    target = 5                                   # the goal of the Lab tab
    print(f"  the workbook: {first['name']} x{first['replicas']}, {second['name']} x{second['replicas']}")

    def replicas(name):
        return num(next(d for d in api_get(api, a.token, "deployments") if d["name"] == name)["replicas"])

    with sync_playwright() as p:
        browser = p.chromium.launch(**({"executable_path": a.chromium} if a.chromium else {}))
        page = browser.new_page(viewport={"width": 1600, "height": 900})
        page.goto(a.url.rstrip("/") + "/vnc.html?autoconnect=1&resize=remote&reconnect=1")
        page.wait_for_selector("#noVNC_password_input", state="visible", timeout=60_000)
        page.fill("#noVNC_password_input", a.password)
        page.click("#noVNC_credentials_button")
        page.wait_for_selector("#noVNC_container canvas", state="visible", timeout=60_000)
        connected = wait(30, lambda: "noVNC_connected" in (page.get_attribute("html", "class") or ""))
        say(connected is not None, "noVNC connected with the VNC password")
        time.sleep(3)
        if shots:
            page.screenshot(path=str(shots / "01-calc-in-the-browser.png"))

        canvas = page.locator("#noVNC_container canvas")
        box = canvas.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        kb = page.keyboard

        def go(ref):
            """Jump to a cell through the Name Box, left of the formula bar, as a person can:
            sheet switching keys do not reach LibreOffice reliably through VNC."""
            kb.press("Escape")
            page.mouse.click(box["x"] + 60, box["y"] + 88)
            kb.press("Control+a")
            kb.type(ref)
            kb.press("Enter")
            time.sleep(0.5)

        def copy(ref, whole=False):
            """What Calc shows in a cell (or, whole=True, the used area from it), through the clipboard."""
            page.evaluate("document.getElementById('noVNC_clipboard_text').value = ''")
            go(ref)
            if whole:
                kb.press("Control+Shift+End")
            kb.press("Control+c")
            wait(20, lambda: page.input_value("#noVNC_clipboard_text") != "")
            kb.press("Escape")
            return page.input_value("#noVNC_clipboard_text").strip()

        def shot(name, ref):
            """A screenshot of Calc at a cell, without the noVNC clipboard panel over it."""
            if not shots:
                return
            go(ref)
            page.evaluate("document.getElementById('noVNC_clipboard_button').click()")
            time.sleep(1)
            page.screenshot(path=str(shots / name))
            page.evaluate("document.getElementById('noVNC_clipboard_button').click()")

        def type_into(ref, value):
            go(ref); kb.type(str(value)); kb.press("Enter")
            return time.time()

        page.evaluate("document.getElementById('noVNC_clipboard_button').click()")   # open the clipboard panel
        check = copy("$Lab.B9")
        say(check.startswith("not yet"), f"the Lab check before any edit: {check!r}")

        # 1. the plausible wrong answer
        type_into("$Deployments.C3", target)
        ran = wait(90, lambda: running(api, a.token, second["name"]) == target)
        check = copy("$Lab.B9")
        say(ran is not None and check.startswith("not yet"),
            f"wrong answer, 5 in the replicas of {second['name']}: its pods follow, and the check says {check!r}")

        # 2. the right answer
        t_cell = type_into("$Deployments.C2", target)
        seen = wait(30, lambda: replicas(first["name"]) == target)
        say(seen is not None, f"the apiserver reads {first['name']} replicas = {target} from the open document"
            + (f" {seen:.1f} s after Enter" if seen is not None else ""))
        ran = wait(90, lambda: running(api, a.token, first["name"]) == target)
        say(ran is not None, f"{target} pods of {first['name']} are Running"
            + (f", {time.time() - t_cell:.1f} s after the cell was typed" if ran is not None else f" (have {running(api, a.token, first['name'])})"))
        passed = wait(20, lambda: copy("$Lab.B9") == "PASS")
        say(passed is not None, f"the Lab check says PASS: {copy('$Lab.B9')!r}")
        shot("02-replicas-typed-in-calc.png", "$Deployments.C2")
        shot("03-lab-check-passes.png", "$Lab.B9")

        # 3. Ctrl+Z takes back the person's edit, not the heartbeats written since: the
        # apiserver writes outside Calc's undo history.
        go("$Deployments.A1")
        kb.press("Control+z")
        back = num(first["replicas"])
        undone = wait(30, lambda: replicas(first["name"]) == back)
        ran = wait(90, lambda: running(api, a.token, first["name"]) == back) if undone is not None else None
        say(undone is not None and ran is not None, f"Ctrl+Z in Calc restores {first['name']} replicas = {back}, and the cluster follows")

        # 4. the cluster writes, Calc shows it
        want = replicas(second["name"]) + 1
        api_post(api, a.token, {"action": "scale", "name": second["name"], "replicas": want})
        ran = wait(90, lambda: running(api, a.token, second["name"]) == want)
        say(ran is not None, f"scaled {second['name']} to {want} through the apiserver; its pods are Running")
        names = sorted(p["name"] for p in api_get(api, a.token, "pods") if p.get("deployment") == second["name"])
        rows = []
        got = wait(30, lambda: sorted(r[0] for r in [l.split("\t") for l in copy("$Pods.A1", whole=True).splitlines()][1:]
                                     if len(r) > 1 and r[1] == second["name"]) == names)
        copied = copy("$Pods.A1", whole=True)
        rows = [l.split("\t") for l in copied.splitlines() if l.strip()]
        in_calc = sorted(r[0] for r in rows[1:] if len(r) > 1 and r[1] == second["name"])
        say(got is not None and in_calc == names, f"the Pods tab in Calc lists {in_calc} (the apiserver: {names})")
        print("    copied from Calc: " + " | ".join(" ".join(r[:4]) for r in rows[:10]))
        shot("04-pods-tab-in-calc.png", "$Pods.A1")
        # leave the workbook as the samples had it
        type_into("$Deployments.C3", num(second["replicas"]))
        browser.close()

    print("calc smoke passed" if not bad else f"calc smoke failed ({bad})")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
