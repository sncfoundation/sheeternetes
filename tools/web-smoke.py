#!/usr/bin/env python3
"""Opens the built site in a real browser and works through the labs by hand.

hack/test-labs.js proves the lab checks on the control plane in Node. What it
cannot see is the page: whether the real Code.gs loads in a browser through
web/labs/loader.js, whether a typed cell reaches the Sheet, whether the buttons
drive the kubelets. So here the labs are solved the way a learner solves them,
by clicking and typing, and the verdict is read from the page.

    tools/web-smoke.py <built site directory | http://served/site> [--shots <directory>]

With a URL the site is not served from disk but opened where it runs, for
example through a port-forward to the Sheeternetes Lab application.
"""
import argparse
import functools
import http.server
import pathlib
import re
import sys
import threading
import urllib.request

from playwright.sync_api import sync_playwright

bad = 0


def say(ok: bool, text: str) -> None:
    global bad
    print(("  ok   " if ok else "  FAIL ") + text)
    bad += 0 if ok else 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("site")
    ap.add_argument("--shots")
    a = ap.parse_args()
    shots = pathlib.Path(a.shots) if a.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    srv = None
    if re.match(r"^https?://", a.site):
        base = a.site.rstrip("/")
    else:
        site = pathlib.Path(a.site).resolve()
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
        handler.log_message = lambda *args: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
    labs_js = urllib.request.urlopen(f"{base}/labs/labs.js").read().decode("utf-8")
    n_labs = len(re.findall(r"^\s+id: '", labs_js, re.M))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def shot(name):
            if shots:
                page.screenshot(path=str(shots / f"{name}.png"))

        def open_lab(lab_id):
            page.goto(f"{base}/labs/?lab={lab_id}")
            page.wait_for_selector("body[data-ready]")
            return page.get_attribute("body", "data-ready") == "1"

        def verdict():
            return page.get_attribute("#verdict", "data-done")

        def tab(name):
            page.click(f'.tabs button[data-tab="{name}"]')

        def type_cell(addr, value):
            # the first click selects the cell, a second click on it starts editing
            page.click(f'td[data-cell="{addr}"]')
            page.click(f'td[data-cell="{addr}"]')
            page.fill(f'td[data-cell="{addr}"] input', value)
            page.press(f'td[data-cell="{addr}"] input', "Enter")

        def heartbeat(n=3):
            for _ in range(n):
                page.click("#heartbeat")

        page.goto(f"{base}/")
        say("Handbook" in page.content() and "Labs" in page.content(), "the front page links the labs and the handbook")
        page.goto(f"{base}/labs/")
        page.wait_for_selector("body[data-ready]")
        listed = page.locator("a[data-lab]").count()
        say(listed == n_labs, f"the lab list shows all {n_labs} labs ({listed})")
        shot("labs-list")

        ids = page.eval_on_selector_all("a[data-lab]", "els => els.map(e => e.dataset.lab)")
        for lab_id in ids:
            ready = open_lab(lab_id)
            say(ready and verdict() == "0", f"{lab_id}: the real Code.gs starts in the browser and the lab starts unsolved")
            shot(f"lab-{lab_id}-start")

        # scale: a wrong value, then the right one, typed into the cell
        open_lab("scale")
        type_cell("C2", "5"); heartbeat()
        say(verdict() == "0", "scale: five replicas typed into C2 do not pass")
        type_cell("C2", "6"); heartbeat()
        tab("Pods")
        say(verdict() == "1", "scale: six replicas typed into C2 pass after the heartbeats")
        running = page.locator("td", has_text=re.compile(r"^Running$")).count()
        say(running == 6, f"scale: the Pods tab shows six Running pods ({running})")
        shot("lab-scale-done")

        # selfheal: stop a kubelet, then move the clock past the heartbeat timeout
        open_lab("selfheal")
        page.click('button[data-kubelet="node-c"]'); heartbeat(2)
        say(verdict() == "0", "selfheal: a stopped kubelet alone is not a failed node yet")
        for _ in range(4):
            page.click("#advance")
        heartbeat(2)
        tab("Events")
        say(verdict() == "1", "selfheal: after 120 seconds the pods run on the surviving nodes")
        shot("lab-selfheal-done")

        # overcommit: the chosen cell holds the scheduler formula
        open_lab("overcommit")
        tab("Pods")
        page.click('td[data-cell="Q2"]')
        fx = page.inner_text(".fbar .content")
        say(fx.startswith("fx") and "XLOOKUP" in fx, "overcommit: the chosen cell shows the scheduler formula in the formula bar")
        shot("lab-overcommit-formula")

        # autoscale: fill the Autoscale row through the cells
        open_lab("autoscale")
        tab("Autoscale")
        page.click("#addrow")
        for addr, v in (("A2", "burner"), ("B2", "50"), ("C2", "1"), ("D2", "3")):
            type_cell(addr, v)
        heartbeat(8)
        say(verdict() == "1", "autoscale: the row typed into the Autoscale tab scales burner to its maximum")
        shot("lab-autoscale-done")

        page.goto(f"{base}/handbook/")
        chapters = page.locator("ol.toc li").count()
        say(chapters >= 10, f"the handbook lists {chapters} chapters")
        page.click("text=The scheduler is a formula")
        say("kube-scheduler" in page.content(), "a handbook chapter opens")
        shot("handbook-chapter")
        page.goto(f"{base}/handbook/install-in-cozystack.html")
        say("cozypkg tap" in page.content(), "the handbook has the Cozystack chapter")
        shot("handbook-cozystack")
        page.goto(f"{base}/ru/handbook/")
        say(page.locator("ol.toc li").count() >= 1, "the Russian handbook builds")

        say(not errors, "no script errors on any page" + (f": {errors[:3]}" if errors else ""))
        browser.close()
    if srv:
        srv.shutdown()
    print("web smoke " + ("passed" if not bad else f"failed: {bad}"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
