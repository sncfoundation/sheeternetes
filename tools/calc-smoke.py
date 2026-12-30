#!/usr/bin/env python3
"""Drives the Sheeternetes Calc application the way a person does: in a browser.

The cluster workbook is open in LibreOffice Calc, and Calc is shown in the browser
through noVNC. This test opens that page in Chromium, types the VNC password, and then:

  1. goes to the replicas cell of the first Deployment and types a new number;
     the apiserver must see it, and the kubelets must run that many pods;
  2. scales another Deployment through the apiserver, as kubectl does through the
     facade, then copies the Pods tab in Calc (Ctrl+Shift+End, Ctrl+C) and reads the
     copy from the noVNC clipboard: the new Pods rows must be in what Calc shows.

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
    target = num(first["replicas"]) + 2
    print(f"  the workbook: {first['name']} x{first['replicas']}, {second['name']} x{second['replicas']}")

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

        # 1. a number typed into the replicas cell (row 2, column C of Deployments)
        go("$Deployments.C2")
        kb.type(str(target)); kb.press("Enter")
        t_cell = time.time()
        seen = wait(30, lambda: num(next(d for d in api_get(api, a.token, "deployments") if d["name"] == first["name"])["replicas"]) == target)
        say(seen is not None, f"the apiserver reads {first['name']} replicas = {target} from the open document"
            + (f" {seen:.1f} s after Enter" if seen is not None else ""))
        ran = wait(90, lambda: running(api, a.token, first["name"]) == target)
        say(ran is not None, f"{target} pods of {first['name']} are Running"
            + (f", {time.time() - t_cell:.1f} s after the cell was typed" if ran is not None else f" (have {running(api, a.token, first['name'])})"))
        if shots:
            page.screenshot(path=str(shots / "02-replicas-typed-in-calc.png"))

        # Ctrl+Z takes back the person's edit, not the heartbeats written since: the
        # apiserver writes with Calc's undo switched off.
        go("$Deployments.A1")
        kb.press("Control+z")
        back = num(first["replicas"])
        undone = wait(30, lambda: num(next(d for d in api_get(api, a.token, "deployments") if d["name"] == first["name"])["replicas"]) == back)
        ran = wait(90, lambda: running(api, a.token, first["name"]) == back) if undone is not None else None
        say(undone is not None and ran is not None, f"Ctrl+Z in Calc restores {first['name']} replicas = {back}, and the cluster follows")

        # 2. the cluster writes, Calc shows it
        want = num(second["replicas"]) + 2
        api_post(api, a.token, {"action": "scale", "name": second["name"], "replicas": want})
        ran = wait(90, lambda: running(api, a.token, second["name"]) == want)
        say(ran is not None, f"scaled {second['name']} to {want} through the apiserver; its pods are Running")
        names = sorted(p["name"] for p in api_get(api, a.token, "pods") if p.get("deployment") == second["name"])

        go("$Pods.A1")
        kb.press("Control+Shift+End"); kb.press("Control+c")
        time.sleep(2)
        page.evaluate("document.getElementById('noVNC_clipboard_button').click()")
        got = wait(20, lambda: second["name"] + "-" in page.input_value("#noVNC_clipboard_text"))
        copied = page.input_value("#noVNC_clipboard_text")
        rows = [l.split("\t") for l in copied.splitlines() if l.strip()]
        in_calc = sorted(r[0] for r in rows[1:] if len(r) > 1 and r[1] == second["name"])
        say(got is not None and in_calc == names,
            f"the Pods tab in Calc lists {in_calc} (the apiserver: {names})")
        print("    copied from Calc: " + " | ".join("\t".join(r[:4]) for r in rows[:8]).replace("\t", " "))
        if shots:
            page.screenshot(path=str(shots / "03-pods-tab-in-calc.png"))
        browser.close()

    print("calc smoke passed" if not bad else f"calc smoke failed ({bad})")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
