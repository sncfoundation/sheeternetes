#!/usr/bin/env bash
#
# End-to-end test of the Cozystack catalog chart `sheeternetes` in demo mode
# (CI only: needs docker + kind).
#
#   kind namespace tenant-e2e, as a Cozystack tenant namespace would be:
#     <release>-apiserver   real Code.gs on an in-memory Sheet (hack/local-apiserver.js)
#     <release>-node-a/b    simulated kubelets (hack/fake-kubelet.js)
#     <release>-api         the Kubernetes API facade
#     <release>-vk          the Virtual Kubelet, pointed at a "tenant cluster"
#                           through kubernetes-dev-admin-kubeconfig/super-admin.svc
#
# In Cozystack that Secret belongs to a tenant Kubernetes; here it points back
# at the kind cluster itself, which is enough to prove the wiring: the chart
# renders what the cluster accepts, the demo control plane schedules, the facade
# answers kubectl, and a pod scheduled to the node "sheet" runs in the Sheet.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
CLUSTER="${CLUSTER:-sheeternetes-e2e}"
NS=tenant-e2e
REL=sheeternetes-e2e
CHART="$here/marketplace/repos/sheeternetes/packages/apps/sheeternetes"
KCTL=(kubectl --context "kind-$CLUSTER")
run="$here/.run"; mkdir -p "$run"
pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT

dump() {
  echo "---- diagnostics"
  "${KCTL[@]}" -n "$NS" get all -o wide || true
  for d in apiserver node-a vk api; do "${KCTL[@]}" -n "$NS" logs "deploy/$REL-$d" --tail=40 || true; done
  "${KCTL[@]}" get nodes -o wide || true
  "${KCTL[@]}" describe pod hello-sheet || true
}

echo "== images"
for img in control-plane:deploy/Containerfile.control-plane kube-facade:kube-facade/Dockerfile virtual-kubelet:virtual-kubelet/Dockerfile; do
  name=${img%%:*}; file=${img#*:}
  docker build -q -t "sheeternetes/$name:e2e" -f "$here/$file" "$here"
  kind load docker-image "sheeternetes/$name:e2e" --name "$CLUSTER"
done

echo "== a tenant namespace and the admin kubeconfig of its \"cluster\""
"${KCTL[@]}" create namespace "$NS"
"${KCTL[@]}" -n "$NS" create serviceaccount tenant-admin
"${KCTL[@]}" create clusterrolebinding tenant-e2e-admin --clusterrole=cluster-admin --serviceaccount="$NS:tenant-admin"
token=$("${KCTL[@]}" -n "$NS" create token tenant-admin --duration=2h)
ca=$("${KCTL[@]}" config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}')
cat > "$run/super-admin.svc" <<EOF
apiVersion: v1
kind: Config
clusters: [{name: dev, cluster: {server: "https://kubernetes.default.svc", certificate-authority-data: $ca}}]
users: [{name: admin, user: {token: $token}}]
contexts: [{name: dev, context: {cluster: dev, user: admin}}]
current-context: dev
EOF
"${KCTL[@]}" -n "$NS" create secret generic kubernetes-dev-admin-kubeconfig --from-file=super-admin.svc="$run/super-admin.svc"

echo "== helm install, as the catalog would"
helm --kube-context "kind-$CLUSTER" install "$REL" "$CHART" -n "$NS" --wait --timeout 5m \
  --set images.controlPlane=sheeternetes/control-plane:e2e \
  --set images.facade=sheeternetes/kube-facade:e2e \
  --set images.virtualKubelet=sheeternetes/virtual-kubelet:e2e \
  --set demoNodes=2 --set virtualKubelet.cluster=dev || { dump; exit 1; }

sheet_token=$("${KCTL[@]}" -n "$NS" get secret "$REL-sheet" -o jsonpath='{.data.token}' | base64 -d)
if [ "$sheet_token" = CHANGE_ME_super_secret ] || [ ${#sheet_token} -ne 40 ]; then echo "the demo token is not generated"; exit 1; fi

echo "== the demo control plane schedules the samples onto the simulated kubelets"
"${KCTL[@]}" -n "$NS" port-forward "svc/$REL-apiserver" 18787:80 > "$run/pf-api.log" 2>&1 & pids+=($!)
sleep 3
ok=""
for _ in $(seq 30); do
  out=$(curl -s "http://127.0.0.1:18787/exec?token=$sheet_token&kind=pods")
  if [ "$(echo "$out" | jq '[.items[] | select(.phase=="Running")] | length')" -ge 4 ]; then ok=1; break; fi
  sleep 3
done
[ -n "$ok" ] || { echo "the samples never reached Running: $out"; dump; exit 1; }
echo "$out" | jq -r '.items[] | "  \(.name) \(.node) \(.phase)"'
if [ "$(curl -s "http://127.0.0.1:18787/exec?token=CHANGE_ME_super_secret&kind=pods" | jq -r .error)" != unauthorized ]; then
  echo "the default token of Code.gs is accepted"; exit 1
fi

echo "== kubectl through the facade, with the kubeconfig the chart wrote"
"${KCTL[@]}" -n "$NS" get secret "$REL-kubeconfig" -o jsonpath='{.data.kubeconfig}' | base64 -d > "$run/sheet.kubeconfig"
"${KCTL[@]}" -n "$NS" port-forward "svc/$REL-api" 6443:6443 > "$run/pf-facade.log" 2>&1 & pids+=($!)
sleep 3
kubectl --kubeconfig "$run/sheet.kubeconfig" get nodes
kubectl --kubeconfig "$run/sheet.kubeconfig" get pods | tee "$run/facade-pods.txt"
grep -q nginx "$run/facade-pods.txt" || { echo "the facade does not list the sample pods"; dump; exit 1; }

echo "== the Sheet as a node of the \"tenant cluster\""
for _ in $(seq 60); do "${KCTL[@]}" get node sheet >/dev/null 2>&1 && break; sleep 2; done
"${KCTL[@]}" wait --for=condition=Ready node/sheet --timeout=120s || { dump; exit 1; }
"${KCTL[@]}" apply -f "$here/virtual-kubelet/examples/hello-pod.yaml"
"${KCTL[@]}" wait --for=condition=Ready pod/hello-sheet --timeout=180s || { dump; exit 1; }
"${KCTL[@]}" get pod hello-sheet -o wide
curl -s "http://127.0.0.1:18787/exec?token=$sheet_token&kind=pods" | jq -e '.items[] | select(.deployment=="default.hello-sheet" and .phase=="Running")' >/dev/null \
  || { echo "hello-sheet is not Running in the Sheet"; dump; exit 1; }
ok=""
for _ in $(seq 30); do
  if "${KCTL[@]}" logs hello-sheet 2>/dev/null | grep -q "hello from"; then ok=1; break; fi
  sleep 2
done
[ -n "$ok" ] || { echo "kubectl logs never reached the Virtual Kubelet"; dump; exit 1; }
echo "kubectl logs: $("${KCTL[@]}" logs hello-sheet)"
"${KCTL[@]}" delete pod hello-sheet --timeout=120s

echo "== uninstall leaves nothing"
helm --kube-context "kind-$CLUSTER" uninstall "$REL" -n "$NS" --wait
left=$("${KCTL[@]}" -n "$NS" get deploy,svc,secret -l "app.kubernetes.io/instance=$REL" --no-headers 2>/dev/null | wc -l)
[ "$left" -eq 0 ] || { echo "left over after uninstall: $left objects"; exit 1; }
echo "PASS: the catalog chart ran Sheeternetes in demo mode, kubectl reached it, and the Sheet served a pod as a node"
