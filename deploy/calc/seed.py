#!/usr/bin/env python3
"""Lay out a new cluster workbook before LibreOffice opens it.

    WORKBOOK_FILE=/data/cluster.ods SAMPLES=1 python3 seed.py

An existing workbook is left as it is (a restart with a volume keeps the cluster). A
new one gets the tabs of the on-prem apiserver and, with SAMPLES=1, the sample
Deployments of setup() in Code.gs: nginx x3 and redis x1."""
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
print(f"[seed] {path}: tabs {', '.join(apiserver.TABS)}" + (", sample Deployments nginx x3, redis x1" if os.environ.get("SAMPLES", "1") == "1" else ""))
