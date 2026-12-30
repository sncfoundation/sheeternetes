#!/usr/bin/env bash
#
# End-to-end test of the catalog chart `sheeternetes-calc` on kind (CI only:
# needs docker + kind + Chromium for Playwright).
#
#   <release>         LibreOffice Calc with cluster.ods open, noVNC, and the on-prem
#                     apiserver writing into the open document over UNO
#   <release>-node-*  simulated kubelets (hack/fake-kubelet.js)
#   <release>-api     the Kubernetes API facade
#
# What it proves: a number typed into a cell in Calc, through the browser, moves
# the pods; a scale through the apiserver shows up as rows in Calc; kubectl
# reaches the workbook through the facade; the workbook survives a restart of the
# pod when it is on a volume; uninstall leaves nothing behind.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
CLUSTER="${CLUSTER:-sheeternetes-e2e}"
NS=tenant-e2e
REL=sheeternetes-calc-e2e
CHART="$here/marketplace/repos/sheeternetes/packages/apps/sheeternetes-calc"
KCTL=(kubectl --context "kind-$CLUSTER")
run="$here/.run"; mkdir -p "$run"
pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT
free_port() { python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }

dump() {
  echo "---- diagnostics"
  "${KCTL[@]}" -n "$NS" get all,pvc -o wide || true
  for c in seed libreoffice novnc apiserver; do "${KCTL[@]}" -n "$NS" logs "deploy/$REL" -c "$c" --tail=40 || true; done
  "${KCTL[@]}" -n "$NS" logs "deploy/$REL-node-a" --tail=20 || true
  "${KCTL[@]}" -n "$NS" describe pod -l app.kubernetes.io/component=calc | tail -30 || true
}

echo "== images"
if [ ! -d "$here/onprem" ]; then
  git clone --quiet https://github.com/sncfoundation/sheeternetes-onprem "$here/onprem"
  git -C "$here/onprem" checkout --quiet "$(cat "$here/deploy/calc/onprem.ref")"
fi
for img in calc:deploy/Containerfile.calc control-plane:deploy/Containerfile.control-plane kube-facade:kube-facade/Dockerfile; do
  name=${img%%:*}; file=${img#*:}
  docker build -q -t "sheeternetes/$name:e2e" -f "$here/$file" "$here"
  kind load docker-image "sheeternetes/$name:e2e" --name "$CLUSTER"
done
"${KCTL[@]}" create namespace "$NS"
# PodSecurity restricted, as a Cozystack tenant namespace enforces it
"${KCTL[@]}" label namespace "$NS" pod-security.kubernetes.io/enforce=restricted

install() {
  helm --kube-context "kind-$CLUSTER" upgrade --install "$REL" "$CHART" -n "$NS" --wait --timeout 8m \
    --set images.calc=sheeternetes/calc:e2e \
    --set images.controlPlane=sheeternetes/control-plane:e2e \
    --set images.facade=sheeternetes/kube-facade:e2e \
    --set demoNodes=2 "$@" || { dump; exit 1; }
}

echo "== helm install, with the workbook on a volume"
install --set persistence.enabled=true
token=$("${KCTL[@]}" -n "$NS" get secret "$REL-sheet" -o jsonpath='{.data.token}' | base64 -d)
vnc=$("${KCTL[@]}" -n "$NS" get secret "$REL-sheet" -o jsonpath='{.data.vncPassword}' | base64 -d)
{ [ ${#token} -eq 40 ] && [ ${#vnc} -eq 8 ]; } || { echo "the token or the VNC password is not generated"; exit 1; }

forward() {   # forward <service> <variable for the local port> <remote port>
  local port; port=$(free_port); printf -v "$2" '%s' "$port"
  "${KCTL[@]}" -n "$NS" port-forward "svc/$1" "$port:$3" >"$run/pf-$1.log" 2>&1 & pids+=($!)
  for _ in $(seq 30); do curl -s -o /dev/null "http://127.0.0.1:$port/" && return 0; sleep 1; done
}
forward "$REL" P_CALC 80
forward "$REL-apiserver" P_API 80

echo "== the samples run on the simulated kubelets"
ok=""
for _ in $(seq 40); do
  out=$(curl -s "http://127.0.0.1:$P_API/?token=$token&kind=pods")
  if [ "$(echo "$out" | jq '[.items[] | select(.phase=="Running")] | length')" -ge 4 ]; then ok=1; break; fi
  sleep 3
done
[ -n "$ok" ] || { echo "the samples never reached Running: $out"; dump; exit 1; }
[ "$(curl -s "http://127.0.0.1:$P_API/?token=wrong&kind=pods" | jq -r .error)" = unauthorized ] || { echo "a wrong token is accepted"; exit 1; }

echo "== Calc in the browser"
python3 "$here/tools/calc-smoke.py" "http://127.0.0.1:$P_CALC" --password "$vnc" \
  --api "http://127.0.0.1:$P_API" --token "$token" ${SHOTS:+--shots "$SHOTS"} || { dump; exit 1; }

echo "== kubectl through the facade"
"${KCTL[@]}" -n "$NS" get secret "$REL-kubeconfig" -o jsonpath='{.data.kubeconfig}' | base64 -d > "$run/calc.kubeconfig"
p=$(free_port)
"${KCTL[@]}" -n "$NS" port-forward "svc/$REL-api" "$p:6443" > "$run/pf-facade.log" 2>&1 & pids+=($!)
sleep 3
sed -i "s#https://127.0.0.1:6443#https://127.0.0.1:$p#" "$run/calc.kubeconfig"
kubectl --kubeconfig "$run/calc.kubeconfig" get pods | tee "$run/calc-pods.txt"
grep -q nginx "$run/calc-pods.txt" || { echo "the facade does not list the pods"; dump; exit 1; }
kubectl --kubeconfig "$run/calc.kubeconfig" scale deployment nginx --replicas=2
for _ in $(seq 30); do
  n=$(curl -s "http://127.0.0.1:$P_API/?token=$token&kind=deployments" | jq -r '.items[] | select(.name=="nginx") | .replicas')
  [ "$n" = 2 ] && break; sleep 2
done
[ "$n" = 2 ] || { echo "kubectl scale did not reach the workbook: replicas=$n"; dump; exit 1; }

echo "== the workbook survives a restart of the pod"
sleep 20     # LibreOffice stores the document every 15 s while it has changes
"${KCTL[@]}" -n "$NS" rollout restart "deploy/$REL"
"${KCTL[@]}" -n "$NS" rollout status "deploy/$REL" --timeout=5m
cleanup; pids=()
forward "$REL-apiserver" P_API 80
for _ in $(seq 30); do
  n=$(curl -s "http://127.0.0.1:$P_API/?token=$token&kind=deployments" | jq -r '.items[] | select(.name=="nginx") | .replicas' 2>/dev/null || true)
  [ -n "$n" ] && break; sleep 2
done
[ "$n" = 2 ] || { echo "after a restart nginx has replicas=$n, not the 2 set before it"; dump; exit 1; }
echo "  nginx replicas after the restart: $n"

echo "== uninstall"
helm --kube-context "kind-$CLUSTER" uninstall "$REL" -n "$NS" --wait
left=$("${KCTL[@]}" -n "$NS" get deploy,svc,secret -l "app.kubernetes.io/instance=$REL" --no-headers 2>/dev/null | wc -l)
[ "$left" -eq 0 ] || { echo "left over after uninstall: $left objects"; exit 1; }
"${KCTL[@]}" -n "$NS" get pvc "$REL-data" >/dev/null && echo "  the workbook volume $REL-data stays, as documented"
echo "PASS: Calc in the browser drove the cluster, the cluster wrote into Calc, kubectl reached it, the workbook survived a restart"
