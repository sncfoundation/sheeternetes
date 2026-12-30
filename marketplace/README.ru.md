[English version](README.md)

# Sheeternetes: подключаемый каталог для Cozystack

Sheeternetes — оркестратор контейнеров, у которого control plane — таблица
Google. Этот каталог делает его внешним приложением Cozystack. Администратор
платформы подключает каталог через `cozypkg`, после чего тенант заказывает
Sheeternetes, лабораторные и справочник в дашборде, как любое другое
приложение.

Каталог следует дизайну `cozymarketplace` из `cozystack/community`
(`design-proposals/cozymarketplace` и `-supplementary`) и каталогу Forgotten
Systems (`tym83/paleocomputing`) и ничего не добавляет к ним сверху.

## Что здесь лежит

```
index/sheeternetes.yaml   запись мета-индекса
repos/sheeternetes        единственный репозиторий каталога
  packages/sources        PackageSource sncf.sheeternetes
  packages/apps           sheeternetes, sheeternetes-lab, sheeternetes-handbook, sheeternetes-workbench
  packages/system         sheeternetes-rd: сгенерированные ApplicationDefinition
tools/                    gen-appdefs.py, check.py, pin-images.py
```

## Как ставится Sheeternetes и почему так

Кластер Sheeternetes — это не набор контроллеров для существующего Kubernetes
и не собственный Kubernetes: его состояние и цикл управления живут в таблице,
вне любого кластера. Кластер может принять у себя всё, что с этой таблицей
разговаривает. Поэтому приложение `sheeternetes` в терминах каталога относится
к случаю **внешнего бэкенда**: доступ к таблице берётся из секрета, который
называет пользователь, и ничего секретного через форму не проходит.

В неймспейсе тенанта приложение ставит:

* **control plane, только в демо-режиме.** `mode: demo` запускает настоящий
  `Code.gs` на таблице в памяти (`hack/local-apiserver.js` — тот же стенд,
  которому уже доверяет CI) с токеном, который генерирует чарт, и
  `demoNodes` имитаций kubelet (`hack/fake-kubelet.js`), которые сообщают о
  каждом полученном поде, что он Running. Это весь цикл без аккаунта Google.
  Состояние хранится в памяти: после перезапуска таблица начинается заново, и
  kubelet'ы заполняют её при следующем сигнале жизни. В `mode: google` ничего
  из этого не создаётся: control plane — ваша таблица, к которой приложение
  обращается через секрет `sheetSecret` с ключами `url` и `token`.
* **фасад Kubernetes API** (`facade: true`), чтобы таблицей управляли `kubectl`
  и `k9s`. Он отвечает по HTTPS с токеном; kubeconfig лежит в секрете
  `<release>-kubeconfig` и рассчитан на `kubectl port-forward svc/<release>-api 6443`.
* **Virtual Kubelet**, если `virtualKubelet.cluster` называет приложение
  Kubernetes того же тенанта. Он регистрирует таблицу как одну ноду этого
  кластера. Под работает в неймспейсе тенанта, там же, где control plane
  Kubernetes тенанта, и обращается к его API через секрет
  `kubernetes-<cluster>-admin-kubeconfig`, ключ `super-admin.svc`, — так же,
  как к этому кластеру обращаются собственные дополнения платформы.

Настоящие хосты с `kubelet.sh` в каталог не входят: им нужен Docker на машине,
а под тенанта такой машиной не является. Они подключаются к кластеру в режиме
google так, как описано в основном README, где бы они ни работали.

Одного репозитория достаточно. Доверия на уровне кластера здесь не нужно
ничему: все поды непривилегированные, работают не от root, с корневой файловой
системой только для чтения и без capabilities, и ни один не пользуется
ServiceAccount управляющего кластера.

## Четыре приложения

<!-- TODO ru: five applications now; the workbench orders Calc too with calc: true -->

| Kind | Имя в каталоге | Что это |
| --- | --- | --- |
| `Sheeternetes` | `sheeternetes` | сторона оркестратора, описанная выше |
| `SheeternetesLab` | `sheeternetes-lab` | семь лабораторных в браузере и разовое задание, которое прогоняет тесты на изменённом `Code.gs` |
| `SheeternetesHandbook` | `sheeternetes-handbook` | документация, которая открывается рядом с кластером |
| `SheeternetesCalc` | `sheeternetes-calc` | <!-- TODO ru: a cluster whose control plane is a LibreOffice Calc workbook, with Calc in the browser --> |
| `SheeternetesWorkbench` | `sheeternetes-workbench` | все три сразу, одним заказом |

`ApplicationDefinition` действует на весь кластер, а в кластере могут быть
другие каталоги со своим справочником или рабочим местом (у Forgotten Systems
есть и то и другое). Поэтому каждое имя, kind и префикс релиза содержат имя
проекта; `check.py` не пропускает имя без него.

### Лабораторные

Лабораторные запускают настоящий `Code.gs` в браузере. `web/labs/loader.js`
загружает `Code.gs`, остальные файлы `.gs` и стенд, которым пользуются тесты
(`hack/sheet-mock.js`, `hack/gas-fakes.js`, `hack/formula-port.js`), и даёт им
те немногие модули Node.js, которых они ждут; `web/labs/sim.js` добавляет
kubelet'ы и часы, которые можно перевести вперёд. Каждая лабораторная в
`web/labs/labs.js` — это начальное состояние кластера, цель, шаги и проверка,
которая читает таблицу. Рядом с проверкой хранятся правильный ответ и
правдоподобный неправильный, и `hack/test-labs.js` в CI требует, чтобы проверка
проходила на первом и не проходила на втором, с обоими скедулерами и в локали с
десятичной запятой.

Чего браузер запустить не может, так это изменённый control plane на тестах
проекта. Для этого есть разовое задание: `runner: true` с `patch` (файлы,
которые накладываются на дерево репозитория) запускает `task: test` (все
`hack/test*.js`), `labs` или `scheduler` и завершается строкой
`VERDICT: PASS` или упавшим заданием.

Те же лабораторные и справочник опубликованы на GitHub Pages:
`tools/build-web.sh` собирает сайт и для `pages.yml`, и для образа `web`,
который раздаёт кластер.

### Справочник

В описании приложения каталога нет поля для документации
(`ApplicationDefinition.spec.dashboard` содержит `description`, `icon`,
`category`, `tags`), поэтому справочник — это часть окружения, которая сама
себя раздаёт. Его главы — разделы основного README и файлы из `docs/`;
`tools/build-handbook.py` собирает их в образ `web`, и вручную ничего не
копируется. С `image: ""` и списком `pages` справочник раздаёт собственные
страницы на обычном nginx.

### Рабочее место

Рабочее место создаёт `HelmRelease` для каждой части по имени артефакта
`<source>-<variant>-<component>`, где точки заменены дефисами:
`sncf-sheeternetes-default-sheeternetes`, `…-sheeternetes-lab`,
`…-sheeternetes-handbook`. Это единственный способ составлять приложения,
который нашёлся в самой платформе (так собрано приложение `harbor`).
Стандартный валидатор эти ссылки не проверяет; `check.py` проверяет и, сдвинув
префикс, убеждается, что проверка умеет не проходить.

## Подключение каталога

```
cozypkg tap oci://ghcr.io/sncfoundation/sheeternetes/catalog:v0.0.0.0.0.10
cozypkg add sncf.sheeternetes
```

или через мета-индекс, с версией, закреплённой в записи:

```
cozypkg search --index index
cozypkg tap --index index sncf-sheeternetes
```

В записи мета-индекса ровно восемь полей, которые принимает строгий разборщик;
тип записи указан в `tags`.

## Проверки

```
make check        # python3 tools/check.py
```

Больше сотни проверок, часть из них — мутации: они нарочно ломают проверяемое и
ждут красного результата. Проверяются мета-индекс и его строгий разбор,
`cozypkg validate` на дереве и на опубликованном виде, сгенерированные описания
в сравнении со схемами чартов, каждый `values.yaml` по его собственной схеме,
ссылки рабочего места, то, что создают режимы demo и google, и куда ведёт
каждая ссылка на секрет, настройки безопасности подов, то, что каждый
названный в чарте образ собирает `publish.yml`, справочник, разовое задание и
проверки лабораторных.

`hack/e2e-catalog.sh` ставит чарт `sheeternetes` в kind в CI: демо-control plane
размещает примеры, `kubectl` отвечает через фасад, а Virtual Kubelet, которому
дан kubeconfig администратора в том же виде, что у Cozystack, запускает под в
таблице и возвращает его журнал. `tools/web-smoke.py` решает лабораторные в
Chromium, нажимая и вводя текст.

## Порядок выпуска

1. Изменение попадает в ветку; `gh workflow run publish.yml --ref <branch> -f tag=dev`
   публикует образы и каталог с тегом `dev`.
2. `tools/sandbox-e2e.sh` в тенанте: поставить приложения с образами `dev` и
   проверить демо-режим, фасад, Virtual Kubelet в Kubernetes тенанта,
   лабораторные в браузере, разовое задание с правильным и сломанным
   изменением и удаление.
3. Если всё зелёное — слияние, тег и `gh workflow run publish.yml --ref master -f tag=vX.Y.Z`:
   релиз закрепляет каждый образ чартов за этим тегом и его дайджестом,
   проверяет, публикует и подписывает каталог; затем `index/sheeternetes.yaml`
   переходит на новую версию.
   <!-- TODO ru: the release also pushes four charts to oci://ghcr.io/sncfoundation/sheeternetes/charts as 0.0.N; the READMEs and INSTALL.md move with the index, and check.py fails if one is left behind -->
