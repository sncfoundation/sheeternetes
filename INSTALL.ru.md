# Как установить Sheeternetes

*English version: [INSTALL.md](INSTALL.md)*

[Что такое Sheeternetes](README.md) · [Справочник](https://sncfoundation.github.io/sheeternetes/ru/handbook/) · [Лабораторные](https://sncfoundation.github.io/sheeternetes/labs/)

## Что вы получите

Sheeternetes — оркестратор контейнеров, у которого control plane — электронная
таблица. В релиз v0.0.0.0.0.10 входят пять приложений:

| Приложение | Что оно даёт | Cozystack | Любой Kubernetes | Свой компьютер |
|---|---|---|---|---|
| Sheeternetes | оркестратор в демонстрационном режиме (настоящий `Code.gs` на таблице в памяти и имитация kubelet) или перед вашей собственной Google-таблицей; `kubectl` через фасад API; по желанию таблица становится нодой Kubernetes тенанта | да | да; Virtual Kubelet нужен kubeconfig администратора в секрете, такой Cozystack хранит для каждого Kubernetes тенанта | да: таблица в вашем аккаунте Google, `kubelet.sh` на любой машине с Docker ([быстрый старт](README.md#quickstart)) |
| Sheeternetes Calc | кластер, у которого control plane — книга LibreOffice Calc, открытая в вашем браузере: вписываете число в ячейку, и поды следуют за ним | да | да | да, в Linux с LibreOffice ([ниже](#на-своём-компьютере)) |
| Sheeternetes Lab | семь лабораторных работ в браузере на настоящем `Code.gs` и задание, которое прогоняет тесты на вашем изменении | да | да | [в сети](https://sncfoundation.github.io/sheeternetes/labs/) |
| Sheeternetes Handbook | эта документация, которая открывается рядом с кластером | да | да | [в сети](https://sncfoundation.github.io/sheeternetes/ru/handbook/) |
| Sheeternetes Workbench | Sheeternetes, лабораторные и справочник (и Calc, если попросить) одним заказом | да | нет: части он заказывает как артефакты подключённого каталога, а каталоги есть только в Cozystack; поставьте части по одной | нет |

## В Cozystack

### Что понадобится

- Cozystack 1.7.0 или новее: это первый релиз, в `cozypkg` которого есть `tap`, команда для подключения каталога.
- Чтобы подключить каталог, нужен доступ администратора к кластеру Cozystack, а чтобы заказывать приложения — доступ к тенанту.
- `cozypkg`, `kubectl` и [командная строка Flux](https://fluxcd.io/flux/installation/#install-the-flux-cli): `cozypkg tap` скачивает каталог командой `flux pull artifact`. Чтобы при подключении проверить подпись каталога, понадобится ещё [cosign](https://docs.sigstore.dev/cosign/system_config/installation/).
- Больше ничего включать не нужно. Kubernetes тенанта нужен, только если вы хотите сделать таблицу его нодой.
- В квоте тенанта при настройках по умолчанию:

| Приложение | Процессор, запросы / лимиты | Память, запросы / лимиты | Диск |
|---|---|---|---|
| Sheeternetes | 0.09 / 2.1 | 192 MiB / 672 MiB | не нужен |
| Sheeternetes Calc | 0.12 / 2.9 | 608 MiB / 2336 MiB | не нужен; 1 GiB с `persistence.enabled` |
| Sheeternetes Lab | 0.01 / 0.2, и 0.5 / 0.5, пока идёт задание с тестами | 16 MiB / 64 MiB, и 512 MiB на задание | не нужен |
| Sheeternetes Handbook | 0.01 / 0.2 | 16 MiB / 64 MiB | не нужен |

Большая часть лимита Sheeternetes Calc приходится на LibreOffice (1 процессор и
1536 MiB), и её можно уменьшить параметром `resources`. В наших прогонах
LibreOffice с открытым учебным кластером занимал от 110 до 155 MiB памяти.

### Как получить cozypkg

Linux, amd64. Для arm64 замените `amd64` во всех именах:

```sh
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-linux-amd64.tar.gz
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-checksums.txt
sha256sum --check --ignore-missing cozypkg-checksums.txt
tar -xzf cozypkg-linux-amd64.tar.gz cozypkg
sudo install cozypkg /usr/local/bin/
```

`sha256sum` выводит `cozypkg-linux-amd64.tar.gz: OK`.

macOS на Apple silicon. Для Intel замените `arm64` на `amd64`:

```sh
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-darwin-arm64.tar.gz
curl -fsSLO https://github.com/cozystack/cozystack/releases/download/v1.8.1/cozypkg-checksums.txt
shasum -a 256 --check --ignore-missing cozypkg-checksums.txt
tar -xzf cozypkg-darwin-arm64.tar.gz cozypkg
sudo install cozypkg /usr/local/bin/
```

### Администратор подключает каталог

Каталог — это один репозиторий, опубликованный как один подписанный артефакт OCI,
тег которого совпадает с версией каталога. Команда `tap` регистрирует каталог,
а `add` добавляет его приложения в каталог каждого тенанта:

```sh
cozypkg tap oci://ghcr.io/sncfoundation/sheeternetes/catalog:v0.0.0.0.0.10
cozypkg add sncf.sheeternetes
```

Чтобы `tap` сначала проверил подпись (для этого нужен cosign), укажите, кто подписал каталог:

```sh
cozypkg tap oci://ghcr.io/sncfoundation/sheeternetes/catalog:v0.0.0.0.0.10 \
  --certificate-identity 'https://github.com/sncfoundation/sheeternetes/.github/workflows/publish.yml@refs/heads/master' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com'
```

`add` спрашивает, какой вариант установить. Вариант один, поэтому нажмите Enter:

```
PackageSource: sncf.sheeternetes
Available variants:
  1. default
Select variant [1]:
```

Если терминала нет, то же самое, что `add`, делает такой манифест:

```yaml
apiVersion: cozystack.io/v1alpha1
kind: Package
metadata:
  name: sncf.sheeternetes
spec:
  variant: default
```

Каталог готов, когда готов пакет, и тогда вторая команда показывает пять приложений:

```sh
kubectl get package sncf.sheeternetes
kubectl get applicationdefinitions | grep sheeternetes
```

### Тенант заказывает приложение

В дашборде откройте категорию **Sheet-Native Computing**, выберите приложение,
дайте ему имя и создайте. У каждого параметра есть значение по умолчанию.

То же самое манифестом, для тенанта с именем `example`:

```yaml
apiVersion: apps.cozystack.io/v1alpha1
kind: SheeternetesCalc
metadata:
  name: demo
  namespace: tenant-example
```

Ресурсы называются по имени приложения и имени заказа, здесь
`sheeternetes-calc-demo`. Дождитесь готовности, возьмите пароль VNC и откройте Calc:

```sh
kubectl -n tenant-example wait deployment/sheeternetes-calc-demo --for=condition=Available --timeout=10m
kubectl -n tenant-example get secret sheeternetes-calc-demo-sheet -o jsonpath='{.data.vncPassword}' | base64 -d; echo
kubectl -n tenant-example port-forward service/sheeternetes-calc-demo 6080:80
```

Откройте <http://localhost:6080/> и введите пароль. В книге есть вкладка Lab,
на которой написано, что и куда вписать. Чтобы у страницы был собственный адрес,
задайте в `host` имя, которое ведёт на ingress кластера; noVNC спросит там тот же
пароль.

`kubectl` работает с кластером в книге через фасад API:

```sh
kubectl -n tenant-example get secret sheeternetes-calc-demo-kubeconfig -o jsonpath='{.data.kubeconfig}' | base64 -d > calc.kubeconfig
kubectl -n tenant-example port-forward service/sheeternetes-calc-demo-api 6443 &
kubectl --kubeconfig calc.kubeconfig get pods
```

Остальные приложения заказываются так же, с kind `Sheeternetes`,
`SheeternetesLab`, `SheeternetesHandbook` и `SheeternetesWorkbench`; их
параметры описаны в [справочнике](https://sncfoundation.github.io/sheeternetes/ru/handbook/).

### Обновление и удаление

Чтобы обновить каталог, администратор запускает `cozypkg tap` с новой версией.
Работающие приложения при этом тоже обновляются.

Тенант удаляет заказ в дашборде или командой

```sh
kubectl -n tenant-example delete sheeternetescalcs.apps.cozystack.io demo
```

Вместе с заказом удаляются все его объекты, кроме тома книги Calc с
`persistence.enabled`: чарт помечает его как сохраняемый, чтобы удаление заказа
не удалило кластер. Когда том больше не нужен, удалите его сами:

```sh
kubectl -n tenant-example delete pvc sheeternetes-calc-demo-data
```

Администратор удаляет каталог, когда заказов больше нет:

```sh
cozypkg del sncf.sheeternetes
cozypkg untap sncf.sheeternetes
```

## В любом Kubernetes

Приложения опубликованы и как Helm-чарты, с образами релиза. Helm нужна версия
из трёх частей, поэтому релизу v0.0.0.0.0.10 соответствует версия чарта 0.0.10.
Чартам нужен Helm 3.8 или новее и одно пространство имён, других прав не нужно:

```bash
helm install sheeternetes-calc oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes-calc --version 0.0.10 \
  --namespace sheeternetes --create-namespace --wait --timeout 10m
kubectl -n sheeternetes get secret sheeternetes-calc-sheet -o jsonpath='{.data.vncPassword}' | base64 -d; echo
kubectl -n sheeternetes port-forward service/sheeternetes-calc 6080:80
```

Откройте <http://localhost:6080/> и введите пароль. Остальные приложения
ставятся так же, а их сервисы называются по именам релизов:

```bash
helm install sheeternetes oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes --version 0.0.10 --namespace sheeternetes --create-namespace --wait
helm install sheeternetes-lab oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes-lab --version 0.0.10 --namespace sheeternetes --create-namespace --wait
helm install sheeternetes-handbook oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes-handbook --version 0.0.10 --namespace sheeternetes --create-namespace --wait
```

Параметры показывает команда
`helm show values oci://ghcr.io/sncfoundation/sheeternetes/charts/sheeternetes-calc --version 0.0.10`.
Workbench как чарт не публикуется: поставьте его части.

## На своём компьютере

Сам Sheeternetes работает на Google-таблице, а `kubelet.sh` запускается на любой
машине с Docker, как описано в [быстром старте](README.md#quickstart).

Sheeternetes Calc работает на рабочем столе Linux с LibreOffice из репозитория
[sheeternetes-onprem](https://github.com/sncfoundation/sheeternetes-onprem). В
Debian и Ubuntu LibreOffice из дистрибутива ставит модуль UNO для системного Python:

```sh
sudo apt install libreoffice-calc python3-uno python3-odf python3-openpyxl
git clone https://github.com/sncfoundation/sheeternetes-onprem
cd sheeternetes-onprem
WORKBOOK=cluster.ods python3 -c 'import apiserver; apiserver._wb()'
soffice --calc --norestore '--accept=socket,host=127.0.0.1,port=2002;urp;' cluster.ods &
WORKBOOK=uno:cluster.ods TOKEN=secret python3 apiserver.py
```

Третья команда создаёт пустую книгу, LibreOffice её открывает, а API-сервер
обслуживает её на порту 8787. Ноды подключаются скриптом `kubelet.sh` из того же
репозитория, а управляет кластером `skctl`, как описано в README репозитория.

## Если не работает

**noVNC пишет `New connection has been rejected with reason: Authentication failure`.**
Пароль — это `vncPassword` из секрета `<release>-sheet`, восемь символов:

```sh
kubectl -n tenant-example get secret sheeternetes-calc-demo-sheet -o jsonpath='{.data.vncPassword}' | base64 -d; echo
```

**API-сервер отвечает 503 с `unavailable: LibreOffice does not answer`.**
LibreOffice ещё запускается или его контейнер перезапускается. Каждый запрос ждёт
его две секунды, а проверка готовности `/healthz` держит API-сервер вне сервиса,
пока LibreOffice снова не ответит; перезапускать сам API-сервер не нужно.
Посмотрите журналы обоих контейнеров:

```sh
kubectl -n tenant-example logs deployment/sheeternetes-calc-demo -c libreoffice --tail=20
kubectl -n tenant-example logs deployment/sheeternetes-calc-demo -c apiserver --tail=20
```

**Сочетание клавиш для перехода между листами (Ctrl+PageUp, Ctrl+PageDown)
открывает не тот лист.** В наших тестах через VNC эти клавиши доходили до
LibreOffice ненадёжно. Щёлкайте по вкладкам листов внизу или вводите адрес ячейки,
например `$Deployments.C2`, в поле имени слева от строки формул.

**Ячейка изменилась, а поды нет.** Поды следуют за ячейкой при следующем сигнале
kubelet. Если задано `demoNodes: 0` и ни один `kubelet.sh` не подключён, запускать
поды некому: вкладка Nodes пуста. Проверьте, что видит API-сервер:

```sh
kubectl -n tenant-example port-forward service/sheeternetes-calc-demo-apiserver 8787:80 &
TOKEN=$(kubectl -n tenant-example get secret sheeternetes-calc-demo-sheet -o jsonpath='{.data.token}' | base64 -d)
curl -s "http://127.0.0.1:8787/?token=$TOKEN&kind=nodes"
```

**`helm install` из `oci://ghcr.io/...` отвечает `unauthorized` или `denied`.**
Чарт, который ещё не сделали публичным, не отдаётся без входа. Это исправляется
на нашей стороне: [откройте issue](https://github.com/sncfoundation/sheeternetes/issues).

**Вы хотели Collabora Online или готовый образ LibreOffice с KasmVNC.** С теми
ограничениями, которые действуют для подов в тенантах Cozystack (не от root, без
capabilities), `lscr.io/linuxserver/libreoffice` останавливался при запуске от
uid 1000, а `collabora/code` завершался с `Failed to spawn coolforkit`, если не
отключить его изоляцию. Почему приложение использует свой образ, объяснено в его
[README](marketplace/repos/sheeternetes/packages/apps/sheeternetes-calc/README.ru.md#почему-такой-libreoffice-в-браузере).
