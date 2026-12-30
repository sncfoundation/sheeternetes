# Ваши поды в таблице из любого кластера Kubernetes (включая Cozystack)

Организациям, которые уже вложились в Kubernetes, Sheeternetes предлагает
миграцию, не требующую миграции: **Sheeternetes Virtual Kubelet** регистрирует
целую таблицу как одну ноду вашего существующего кластера. Поды, которые её
выбирают, записываются во вкладку Deployments, скедулер на формулах размещает
их на хосте с `kubelet.sh`, а обратно они возвращаются обычными подами — со
статусом, IP и `kubectl logs`.

```
kubectl get nodes
NAME            STATUS   ROLES    AGE   VERSION
sheet           Ready    agent    1m    v0.0.0.0.0.4-sheeternetes
```

Установите его в кластер (он работает одним Deployment, и ему нужны только
адрес веб-приложения и токен вашей таблицы):

```bash
kubectl create namespace sheeternetes
kubectl -n sheeternetes create secret generic sheeternetes-sheet \
  --from-literal=url=https://script.google.com/macros/s/XXXX/exec \
  --from-literal=token=your-secret
kubectl apply -f virtual-kubelet/deploy/sheeternetes-vk.yaml
kubectl apply -f virtual-kubelet/examples/hello-pod.yaml   # выбирает таблицу
kubectl logs hello-sheet                                    # привет из таблицы
```

Под соглашается на таблицу через `nodeSelector: {sheeternetes.io/sheet: "true"}`
и toleration для taint `sheeternetes.io/sheet` с эффектом NoSchedule, поэтому
случайно в таблицу ничего не попадёт. В **Cozystack** Kubernetes тенанта — это
обычный кластер Kubernetes: скачайте его kubeconfig из дашборда и выполните те
же команды на нём, и таблица войдёт в тенант ещё одной нодой.

Как под ложится на таблицу: один под — одна строка вкладки Deployments
`<namespace>.<name>` с `replicas: 1`; образ единственного контейнера, его
`command` и `args` (экранированные для `sh -c` у kubelet) и запросы CPU и памяти
(при их отсутствии — лимиты; по умолчанию 100m и 64Mi) переносятся как есть.
IP пода — это IP хоста с `kubelet.sh`. `kubectl logs` возвращает последние
`LOG_TAIL` строк (по умолчанию 20), которые каждый `kubelet.sh` присылает с
каждым сигналом жизни в новую вкладку **Logs**. Не поддерживаются: поды из
нескольких контейнеров (отклоняются), env, тома и пробы (не учитываются),
`exec`, `attach`, `port-forward`.

Образ — `ghcr.io/sncfoundation/sheeternetes-vk` (собирается из
`virtual-kubelet/Dockerfile`; соберите сами через
`docker build -f virtual-kubelet/Dockerfile .`). Флаги программы:
`--nodename`, `--sheet-url`/`SHEET_URL`, `--sheet-token`/`SHEET_TOKEN`,
`--internal-ip`/`VK_INTERNAL_IP`, `--listen`, `--tls-cert`/`--tls-key` (по
умолчанию — самоподписанный сертификат), `--kubeconfig`.

CI доказывает это от начала до конца на каждом PR
(`hack/e2e-virtual-kubelet.sh`): кластер kind запускает Virtual Kubelet с
`hack/local-apiserver.js`, настоящим `kubelet.sh` и Docker, под доходит до
Running, `kubectl logs` показывает его вывод, а `kubectl delete` удаляет
контейнер.
