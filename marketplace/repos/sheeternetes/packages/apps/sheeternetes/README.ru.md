[English version](README.md)

# sheeternetes

Сторона оркестратора кластера Sheeternetes в тенанте Cozystack. Control plane
Sheeternetes — таблица, поэтому приложение ставит то, что с ней разговаривает:
в демо-режиме саму таблицу, которая хранится в памяти; Kubernetes API перед
ней; и Virtual Kubelet, который делает её нодой Kubernetes тенанта.

## Режимы

**`demo`** запускает настоящий `Code.gs` на таблице в памяти
(`hack/local-apiserver.js`) со сгенерированным токеном и `demoNodes` имитаций
kubelet (`hack/fake-kubelet.js`, `node-a`, `node-b`, …), которые сообщают о
каждом полученном поде, что он Running. Аккаунт Google не нужен. Состояние
хранится в памяти пода и после перезапуска начинается заново.

**`google`** работает с вашей таблицей. Создайте секрет с адресом её
веб-приложения и токеном и укажите его имя в `sheetSecret`:

```
kubectl -n tenant-<name> create secret generic my-sheet \
  --from-literal=url=https://script.google.com/macros/s/XXXX/exec \
  --from-literal=token=your-secret
```

## Параметры

| параметр | по умолчанию | что делает |
|---|---|---|
| `mode` | `demo` | `demo` или `google` |
| `sheetSecret` | `""` | google: секрет с ключами `url` и `token` |
| `demoNodes` | `3` | demo: число имитаций kubelet, от 1 до 8 |
| `demoNodeCPU` / `demoNodeMemory` | `4000` / `8192` | demo: ёмкость каждой ноды в милликорах и МиБ |
| `samples` | `true` | demo: начать с примеров Deployment из `setup()` |
| `scheduler` | `formula` | demo: `formula` или `script` |
| `facade` | `true` | отвечать как Kubernetes API; kubeconfig в секрете `<release>-kubeconfig` |
| `virtualKubelet.cluster` | `""` | приложение Kubernetes этого тенанта, к которому таблица подключится нодой |
| `virtualKubelet.nodeName` | `sheet` | имя этой ноды |
| `images.*` | `ghcr.io/sncfoundation/sheeternetes/…` | control plane, фасад, Virtual Kubelet |

## Как пользоваться

```
kubectl -n tenant-<name> get secret sheeternetes-<app>-kubeconfig -o jsonpath='{.data.kubeconfig}' | base64 -d > sheet.kubeconfig
kubectl -n tenant-<name> port-forward svc/sheeternetes-<app>-api 6443 &
kubectl --kubeconfig sheet.kubeconfig get pods
```

С `virtualKubelet.cluster: dev` в Kubernetes тенанта `dev` появляется нода
`sheet`; под, который выбирает `sheeternetes.io/sheet: "true"` и переносит
taint с тем же именем, работает в таблице
(`virtual-kubelet/examples/hello-pod.yaml`).
