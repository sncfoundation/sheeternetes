# Установка в Cozystack

Sheeternetes поставляется как каталог внешних приложений для
[Cozystack](https://cozystack.io), платформы для построения облаков. Каталог —
это один репозиторий, опубликованный одним подписанным артефактом OCI, тег
которого и есть версия; он добавляет в каталог тенанта четыре приложения:

| Приложение | Что оно ставит |
| --- | --- |
| **Sheeternetes** | сторону оркестратора: в режиме `demo` — настоящий `Code.gs` на таблице в памяти с имитацией kubelet'ов, в режиме `google` — вашу таблицу; перед ней — фасад Kubernetes API; и, если назвать Kubernetes тенанта, Virtual Kubelet, который делает таблицу одной из его нод |
| **Sheeternetes Lab** | семь лабораторных в браузере (о них ниже) и разовое задание, которое прогоняет тесты на вашем изменении `Code.gs` |
| **Sheeternetes Handbook** | эту документацию, которая открывается рядом с кластером |
| **Sheeternetes Workbench** | все три сразу |

Ничему в каталоге не нужно доверие на уровне кластера: все поды работают
непривилегированными в неймспейсе тенанта. Control plane кластера Sheeternetes
по-прежнему таблица; в Cozystack работает то, что с ней разговаривает.

Администратор платформы подключает каталог один раз:

```bash
cozypkg tap oci://ghcr.io/sncfoundation/sheeternetes/catalog:v0.0.0.0.0.11
cozypkg add sncf.sheeternetes
```

С мета-индексом из `marketplace/index` работает и короткое имя, закреплённое за
версией, которую называет запись:

```console
$ cozypkg search --index marketplace/index
NAME               OCI REF                                           DESCRIPTION
sncf-sheeternetes  oci://ghcr.io/sncfoundation/sheeternetes/catalog  Sheeternetes, a container orchestrator whose control plane is a Google Sheet, with browser labs and a handbook
$ cozypkg tap --index marketplace/index sncf-sheeternetes
```

Затем тенант создаёт приложения в дашборде или через `kubectl` в неймспейсе
тенанта. Демо-режиму аккаунт Google не нужен:

```yaml
apiVersion: apps.cozystack.io/v1alpha1
kind: SheeternetesWorkbench
metadata:
  name: demo
spec:
  mode: demo
```

Со своей таблицей сначала сохраните адрес её веб-приложения и токен в секрете;
форма принимает только имя секрета, поэтому ни одно из значений через
приложение не проходит:

```bash
kubectl -n tenant-<name> create secret generic my-sheet \
  --from-literal=url=https://script.google.com/macros/s/XXXX/exec \
  --from-literal=token=your-secret
```

```yaml
apiVersion: apps.cozystack.io/v1alpha1
kind: Sheeternetes
metadata:
  name: prod
spec:
  mode: google
  sheetSecret: my-sheet
  virtualKubelet:
    cluster: dev        # приложение Kubernetes этого тенанта
    nodeName: sheet
```

Virtual Kubelet работает в неймспейсе тенанта, рядом с control plane
Kubernetes тенанта, и обращается к нему через секрет
`kubernetes-<cluster>-admin-kubeconfig`, который Cozystack хранит для
дополнений этого кластера. В кластере тенанта таблица появляется как нода
`sheet`; под соглашается на неё так, как описано выше.

К самой таблице `kubectl` обращается через фасад API; его kubeconfig лежит в
секрете `<release>-kubeconfig`:

```bash
kubectl -n tenant-<name> get secret sheeternetes-prod-kubeconfig -o jsonpath='{.data.kubeconfig}' | base64 -d > sheet.kubeconfig
kubectl -n tenant-<name> port-forward svc/sheeternetes-prod-api 6443 &
kubectl --kubeconfig sheet.kubeconfig get nodes
```

Лабораторные и справочник опубликованы и на GitHub Pages из той же сборки:
[sncfoundation.github.io/sheeternetes](https://sncfoundation.github.io/sheeternetes/).
Как каталог собирается, проверяется и выпускается, описано в
[marketplace/README.ru.md](https://github.com/sncfoundation/sheeternetes/blob/master/marketplace/README.ru.md).
