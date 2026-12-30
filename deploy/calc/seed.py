#!/usr/bin/env python3
"""Lay out a new cluster workbook before LibreOffice opens it.

    WORKBOOK_FILE=/data/cluster.ods SAMPLES=1 python3 seed.py

An existing workbook is left as it is (a restart with a volume keeps the cluster). A
new one gets the tabs of the on-prem apiserver and, with SAMPLES=1, the sample
Deployments of setup() in Code.gs, nginx x3 and redis x1, and a Lab tab: the first
lab of the browser labs, scaling by editing a cell, with its check as a formula that
Calc recomputes whenever the apiserver writes the Pods tab."""
import os, sys
path = os.environ.get("WORKBOOK_FILE", "/data/cluster.ods")
if os.path.exists(path):
    print(f"[seed] {path} exists, kept"); sys.exit(0)
os.environ["WORKBOOK"] = path
sys.path.insert(0, os.environ.get("ONPREM_DIR", "/opt/onprem"))
import apiserver
apiserver._wb()
if os.environ.get("SAMPLES", "1") == "1":
    for d in ({"name": "nginx", "image": "nginx:alpine", "replicas": 3, "cpu_req": 100, "mem_req": 64},
              {"name": "redis", "image": "redis:alpine", "replicas": 1, "cpu_req": 150, "mem_req": 128}):
        apiserver.upsert_deployment(d)
LAB = [
    ("Lab: scale a Deployment by editing a cell", None),
    ("", None),
    ("Goal", "Run five pods of nginx without touching a command line."),
    ("Step 1", "Open the Deployments tab. Row 2 is the Deployment nginx with three replicas."),
    ("Step 2", "Select cell C2 (replicas), type 5 and press Enter. This is the whole kubectl scale."),
    ("Step 3", "Open the Pods tab: within a heartbeat of the kubelets the apiserver adds the new pods, and the kubelets report them Running."),
    ("", None),
    ("Running nginx pods", "of:=COUNTIFS([$Pods.$B$2:.$B$1000];\"nginx\";[$Pods.$D$2:.$D$1000];\"Running\")"),
    ("Check", "of:=IF([.$B$8]=5;\"PASS\";\"not yet: \"&[.$B$8]&\" of 5 nginx pods are Running\")"),
]


def add_lab(path):
    """The Lab tab, written with odfpy: the apiserver's own writer keeps no formulas."""
    from odf.opendocument import load
    from odf.style import Style, TableColumnProperties
    from odf.table import Table, TableColumn, TableRow, TableCell
    from odf.text import P
    doc = load(path)
    wide = Style(name="LabLabels", family="table-column")
    wide.addElement(TableColumnProperties(columnwidth="1.6in"))
    doc.automaticstyles.addElement(wide)
    table = Table(name="Lab")
    table.addElement(TableColumn(stylename=wide))
    for label, value in LAB:
        tr = TableRow()
        a = TableCell(valuetype="string"); a.addElement(P(text=label)); tr.addElement(a)
        if value is None:
            pass
        elif value.startswith("of:="):
            tr.addElement(TableCell(formula=value))
        else:
            b = TableCell(valuetype="string"); b.addElement(P(text=value)); tr.addElement(b)
        table.addElement(tr)
    doc.spreadsheet.addElement(table)
    doc.save(path)


if os.environ.get("SAMPLES", "1") == "1":
    add_lab(path)
print(f"[seed] {path}: tabs {', '.join(apiserver.TABS)}" + (", sample Deployments nginx x3, redis x1, Lab" if os.environ.get("SAMPLES", "1") == "1" else ""))
