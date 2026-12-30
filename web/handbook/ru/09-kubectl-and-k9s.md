# kubectl и k9s, нацеленные на таблицу

Мышечная память — последняя привязка к поставщику. **Фасад Kubernetes API**
отвечает как Kubernetes API перед таблицей, поэтому настоящий `kubectl` — и всё
остальное, что говорит на этом API, — управляет Sheeternetes напрямую:

```bash
go run ./kube-facade --sheet-url https://script.google.com/macros/s/XXXX/exec \
  --sheet-token your-secret --token choose-one --write-kubeconfig sheet.kubeconfig
export KUBECONFIG=sheet.kubeconfig
kubectl get nodes
kubectl create deployment web --image=traefik/whoami --replicas=3
kubectl get pods -o wide -w
kubectl scale deployment web --replicas=6
kubectl describe pod web-…            # события берутся из вкладки Events
kubectl logs web-…                    # хвосты из вкладки Logs
kubectl cordon node-a                 # переключает ячейку `schedulable`
kubectl delete deployment web
```

Что обслуживается: discovery (`/api`, `/apis`, `/version`, минимальный
`/openapi/v2`), core/v1 **Pods** (get, list, watch, delete, `log`), **Nodes**
(get, list, watch, patch → cordon), **Events**, **Namespaces**; apps/v1
**Deployments** (create, get, list, watch, patch/update, delete и подресурс
`scale`) и пустой список **ReplicaSets**, чтобы `kubectl describe deployment`
был доволен; серверные таблицы для `kubectl get`; селекторы по меткам и полям
(`spec.nodeName`, `involvedObject.*`); патчи JSON, merge и strategic-merge;
тела запросов в protobuf (их посылает свежий kubectl). `SelfSubjectAccessReview`
всегда отвечает «да»: таблица открыта для всех. Watch опрашивает таблицу
(`--poll`, по умолчанию 2 с) и передаёт потоком различия; закладки
`sendInitialEvents` поддерживаются, поэтому `kubectl delete` ждёт правильно.

Неймспейсы: строки, которые пишет Virtual Kubelet, называются
`<namespace>.<name>`; всё остальное лежит в `default`. Без `--token` фасад
говорит на обычном HTTP на `127.0.0.1`; с токеном он отвечает по HTTPS с
самоподписанным сертификатом (kubectl никогда не посылает токены по HTTP), а
kubeconfig, который он записывает, пропускает проверку сертификата.

CI управляет им настоящим `kubectl` (`hack/e2e-kube-facade.sh`): discovery,
`get`, `describe` (pod, deployment, node), `create deployment`, `scale`, `logs`,
`get -w`, `cordon`/`uncordon`, `delete pod` (его заменяет Deployment) и
`delete deployment` — один раз с имитацией kubelet и один раз с `kubelet.sh` и
настоящими контейнерами Docker. k9s пользуется теми же адресами, но в CI не
входит.
