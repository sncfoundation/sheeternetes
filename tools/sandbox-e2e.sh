#!/usr/bin/env bash
# `check && say ok … || say no …` is safe here: say always succeeds. Helpers are
# called through wait_for and trap, which shellcheck cannot follow.
# shellcheck disable=SC2015,SC2317,SC2329
#
# End-to-end check of the Sheeternetes catalog in a live Cozystack tenant,
# before a tag. What kind in CI (hack/e2e-catalog.sh) cannot show: the tenant's
# network policies, its permissions, the real admin kubeconfig of a tenant
# Kubernetes, and the images as published to ghcr.
#
# The applications are installed with helm from this tree, as the tenant: the
# catalog is not connected to the cluster before the merge, so there are no
# ApplicationDefinitions to order them through yet.
#
#   tools/sandbox-e2e.sh
#
# Variables:
#   TENANT_KUBECONFIG, TENANT_CONTEXT, NS   whose identity installs (the tenant)
#   CLUSTER                                 a Kubernetes application of the tenant;
#                                           empty skips the Virtual Kubelet part
#   TAG                                     image tag pushed by publish.yml (default dev)
#   KEEP=1                                  leave the applications installed for a look
#   SHOTS                                   directory for screenshots of the labs and of Calc
#   ONLY=calc                               only the Sheeternetes Calc part
#   CALC_CPU                                CPU limit of LibreOffice (default 1; a tight quota: 500m)
#   CHROMIUM                                a Chromium binary for Playwright (default: its own)
set -uo pipefail
TENANT_KUBECONFIG=${TENANT_KUBECONFIG:?the tenant kubeconfig}
TENANT_CONTEXT=${TENANT_CONTEXT:-}
NS=${NS:?the tenant namespace}
CLUSTER=${CLUSTER:-}
TAG=${TAG:-dev}
KEEP=${KEEP:-0}
SHOTS=${SHOTS:-}
ONLY=${ONLY:-}
CALC_CPU=${CALC_CPU:-1}
CHROMIUM=${CHROMIUM:-}
HERE=$(cd "$(dirname "$0")/.." && pwd)
APPS="$HERE/marketplace/repos/sheeternetes/packages/apps"
REL=sheeternetes-sandbox
P="ghcr.io/sncfoundation/sheeternetes"
ctx=(); [ -n "$TENANT_CONTEXT" ] && ctx=(--context "$TENANT_CONTEXT")
k() { kubectl --kubeconfig "$TENANT_KUBECONFIG" "${ctx[@]}" -n "$NS" "$@"; }
h() { helm --kubeconfig "$TENANT_KUBECONFIG" ${TENANT_CONTEXT:+--kube-context "$TENANT_CONTEXT"} -n "$NS" "$@"; }
run=$(mktemp -d)
pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null; done; rm -rf "$run"; }
trap cleanup EXIT

bad=0
say() { if [ "$1" = ok ]; then echo "  ok   $2"; else echo "  FAIL $2"; bad=1; fi; }
step() { echo; echo "── $*"; }
wait_for() {
  local limit=$1 what=$2; shift 2; local s=0
  until "$@" >/dev/null 2>&1; do
    [ $s -ge "$limit" ] && { echo "  … $what: gave up after ${limit} s"; return 1; }
    sleep 5; s=$((s+5))
  done
}
free_port() { python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
forward() {   # forward <service> <variable for the local port> <remote port>
  # A free local port each time: other port-forwards on the same machine would
  # otherwise answer for this tenant's services.
  local port; port=$(free_port); printf -v "$2" '%s' "$port"
  k port-forward "svc/$1" "$port:$3" >"$run/pf-$1.log" 2>&1 & pids+=($!)
  wait_for 30 "port-forward $1" sh -c "nc -z 127.0.0.1 $port"
}

calc_part() {
  local CREL=sheeternetes-calc-sandbox
  step "Sheeternetes Calc: the workbook open in LibreOffice, in a browser (images :$TAG)"
  h upgrade --install "$CREL" "$APPS/sheeternetes-calc" --wait --timeout 10m \
    --set "images.calc=$P/calc:$TAG" --set "images.controlPlane=$P/control-plane:$TAG" --set "images.facade=$P/kube-facade:$TAG" \
    --set demoNodes=2 --set "resources.cpu=$CALC_CPU" >/dev/null \
    && say ok "Sheeternetes Calc is up" || say no "Sheeternetes Calc did not come up: $(k get pods -l app.kubernetes.io/instance=$CREL --no-headers | tr '\n' ';')"
  local ctoken vnc; ctoken=$(k get secret "$CREL-sheet" -o jsonpath='{.data.token}' | base64 -d)
  vnc=$(k get secret "$CREL-sheet" -o jsonpath='{.data.vncPassword}' | base64 -d)
  forward "$CREL-apiserver" P_CAPI 80
  forward "$CREL" P_CALC 80
  calc_running() { [ "$(curl -s "http://127.0.0.1:$P_CAPI/?token=$ctoken&kind=pods" | jq '[.items[] | select(.phase=="Running")] | length')" -ge 4 ]; }
  wait_for 180 "Calc samples Running" calc_running && say ok "the samples of the workbook are Running on the simulated kubelets" \
    || say no "the samples of the workbook did not reach Running"
  python3 "$HERE/tools/calc-smoke.py" "http://127.0.0.1:$P_CALC" --password "$vnc" --api "http://127.0.0.1:$P_CAPI" --token "$ctoken" \
    ${SHOTS:+--shots "$SHOTS/calc"} ${CHROMIUM:+--chromium "$CHROMIUM"} | sed 's/^/  /'
  [ "${PIPESTATUS[0]}" = 0 ] && say ok "Calc in the browser drives the cluster, and the cluster writes into Calc" || say no "calc smoke failed"
  k get secret "$CREL-kubeconfig" -o jsonpath='{.data.kubeconfig}' | base64 -d > "$run/calc.kubeconfig"
  forward "$CREL-api" P_CFACADE 6443
  sed -i "s#https://127.0.0.1:6443#https://127.0.0.1:$P_CFACADE#" "$run/calc.kubeconfig"
  out=$(kubectl --kubeconfig "$run/calc.kubeconfig" get pods 2>&1)
  printf '    %s\n' "${out//$'\n'/$'\n'    }"
  echo "$out" | grep -q nginx && say ok "kubectl get pods answers from the workbook" || say no "the facade did not list the pods of the workbook"
  if [ "$KEEP" != 1 ]; then
    h uninstall "$CREL" --wait >/dev/null
    left=$(k get deploy,svc,secret,pvc -l "app.kubernetes.io/instance=$CREL" --no-headers 2>/dev/null | wc -l)
    [ "$left" -eq 0 ] && say ok "Sheeternetes Calc left nothing behind" || say no "Sheeternetes Calc left $left objects"
  fi
}

if [ "$ONLY" = calc ]; then
  calc_part
  echo
  [ $bad = 0 ] && echo "sandbox check passed" || echo "sandbox check failed"
  exit $bad
fi

step "installing as the tenant (images :$TAG)"
vk=(); [ -n "$CLUSTER" ] && vk=(--set "virtualKubelet.cluster=$CLUSTER")
h upgrade --install "$REL" "$APPS/sheeternetes" --wait --timeout 10m \
  --set "images.controlPlane=$P/control-plane:$TAG" --set "images.facade=$P/kube-facade:$TAG" \
  --set "images.virtualKubelet=$P/virtual-kubelet:$TAG" "${vk[@]}" >/dev/null \
  && say ok "Sheeternetes (demo mode) is up" || say no "Sheeternetes did not come up: $(k get pods -l app.kubernetes.io/instance=$REL --no-headers | tr '\n' ';')"
h upgrade --install "$REL-lab" "$APPS/sheeternetes-lab" --wait --timeout 5m \
  --set "images.web=$P/web:$TAG" --set "images.runner=$P/control-plane:$TAG" >/dev/null \
  && say ok "the labs are up" || say no "the labs did not come up"
h upgrade --install "$REL-handbook" "$APPS/sheeternetes-handbook" --wait --timeout 5m --set "image=$P/web:$TAG" >/dev/null \
  && say ok "the handbook is up" || say no "the handbook did not come up"

step "the demo control plane schedules onto the simulated kubelets"
token=$(k get secret "$REL-sheet" -o jsonpath='{.data.token}' | base64 -d)
forward "$REL-apiserver" P_API 80
pods_running() { [ "$(curl -s "http://127.0.0.1:$P_API/exec?token=$token&kind=pods" | jq '[.items[] | select(.phase=="Running")] | length')" -ge 4 ]; }
wait_for 120 "samples Running" pods_running && say ok "the samples of setup() are Running: $(curl -s "http://127.0.0.1:$P_API/exec?token=$token&kind=pods" | jq -r '[.items[] | "\(.name)@\(.node)"] | join(" ")')" \
  || say no "the samples did not reach Running"
[ "$(curl -s "http://127.0.0.1:$P_API/exec?token=CHANGE_ME_super_secret&kind=pods" | jq -r .error)" = unauthorized ] \
  && say ok "the default token of Code.gs is refused" || say no "the default token of Code.gs is accepted"

step "kubectl through the facade"
k get secret "$REL-kubeconfig" -o jsonpath='{.data.kubeconfig}' | base64 -d > "$run/sheet.kubeconfig"
forward "$REL-api" P_FACADE 6443
sed -i "s#https://127.0.0.1:6443#https://127.0.0.1:$P_FACADE#" "$run/sheet.kubeconfig"
out=$(kubectl --kubeconfig "$run/sheet.kubeconfig" get pods 2>&1)
printf '    %s\n' "${out//$'\n'/$'\n'    }"
echo "$out" | grep -q nginx && say ok "kubectl get pods answers from the Sheet" || say no "the facade did not list the pods"

if [ -n "$CLUSTER" ]; then
  step "the Sheet as a node of the tenant Kubernetes $CLUSTER"
  k get secret "kubernetes-$CLUSTER-admin-kubeconfig" -o jsonpath='{.data.super-admin\.conf}' | base64 -d > "$run/tenant.kubeconfig"
  t() { kubectl --kubeconfig "$run/tenant.kubeconfig" "$@"; }
  wait_for 180 "node sheet Ready" t wait --for=condition=Ready node/sheet --timeout=5s \
    && say ok "node sheet is Ready: $(t get node sheet --no-headers)" || say no "node sheet did not become Ready: $(k logs deploy/$REL-vk --tail=5 | tr '\n' ' ')"
  t apply -f "$HERE/virtual-kubelet/examples/hello-pod.yaml" >/dev/null
  wait_for 180 "hello-sheet Ready" t wait --for=condition=Ready pod/hello-sheet --timeout=5s \
    && say ok "a pod of the tenant cluster runs in the Sheet" || say no "hello-sheet did not become Ready"
  logs=$(t logs hello-sheet 2>&1)
  echo "$logs" | grep -q "hello from" && say ok "kubectl logs reaches the Virtual Kubelet: $logs" \
    || say no "kubectl logs did not reach the Virtual Kubelet: $logs"
  t delete pod hello-sheet --wait=false >/dev/null
fi

step "the labs and the handbook in a browser"
forward "$REL-lab" P_LAB 80
python3 "$HERE/tools/web-smoke.py" "http://127.0.0.1:$P_LAB" ${SHOTS:+--shots "$SHOTS"} | sed 's/^/  /'
[ "${PIPESTATUS[0]}" = 0 ] && say ok "every lab starts from the cluster and the solved ones pass" || say no "web smoke failed"
forward "$REL-handbook" P_BOOK 80
curl -sf "http://127.0.0.1:$P_BOOK/handbook/install-in-cozystack.html" | grep -q "cozypkg tap" \
  && say ok "the handbook serves its Cozystack chapter" || say no "the handbook does not serve its chapters"

step "the runner checks a change: the original Code.gs passes, a broken one fails"
verdict() {   # verdict <values file> -> exit code of the job
  h upgrade --install "$REL-run" "$APPS/sheeternetes-lab" -f "$1" --set web=false --set runner=true --set task=test \
    --set "images.runner=$P/control-plane:$TAG" >/dev/null
  k wait --for=condition=complete "job/$REL-run-test" --timeout=600s >/dev/null 2>&1 && r=0 || r=1
  k logs "job/$REL-run-test" --tail=3 | sed 's/^/    /'
  h uninstall "$REL-run" --wait >/dev/null
  return "$r"
}
python3 - "$HERE/Code.gs" "$run/good.yaml" "$run/bad.yaml" <<'PY'
import sys, yaml
src = open(sys.argv[1]).read()
broken = src.replace("const HEARTBEAT_TIMEOUT_MS = 90 * 1000;", "const HEARTBEAT_TIMEOUT_MS = 0;")
assert broken != src
yaml.safe_dump({"patch": [{"path": "Code.gs", "content": src}]}, open(sys.argv[2], "w"))
yaml.safe_dump({"patch": [{"path": "Code.gs", "content": broken}]}, open(sys.argv[3], "w"))
PY
verdict "$run/good.yaml" && say ok "the unchanged Code.gs passes the suites" || say no "the unchanged Code.gs fails"
verdict "$run/bad.yaml" && say no "a zero heartbeat timeout passes the suites" || say ok "a zero heartbeat timeout fails the suites"

calc_part

if [ "$KEEP" != 1 ]; then
  step "uninstall"
  h uninstall "$REL" "$REL-lab" "$REL-handbook" --wait >/dev/null
  left=$(k get deploy,svc,secret,job -l "app.kubernetes.io/instance in ($REL,$REL-lab,$REL-handbook)" --no-headers 2>/dev/null | wc -l)
  [ "$left" -eq 0 ] && say ok "nothing is left" || say no "left over: $left objects"
fi

echo
[ $bad = 0 ] && echo "sandbox check passed" || echo "sandbox check failed"
exit $bad
