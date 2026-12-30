[English version](README.md)

# sheeternetes-calc

Кластер Sheeternetes, у которого control plane — книга LibreOffice Calc. Книга
`cluster.ods` открыта в LibreOffice внутри пода, и вы видите её в браузере: на
вкладке Deployments записано, что вы хотите получить, а на вкладках Pods и Nodes —
что сделал кластер. Если вписать `5` в ячейку с числом реплик Deployment и нажать
Enter, кластер запустит пять подов, а если масштабировать его через `kubectl`,
новые строки появятся на вкладке Pods прямо у вас на глазах.

## Что запускается

| Под | Что он делает |
|---|---|
| `<release>` | LibreOffice Calc на экране VNC (TigerVNC `Xvnc` и оконный менеджер `matchbox`), noVNC, который показывает этот экран в браузере, и API-сервер из [sheeternetes-onprem](https://github.com/sncfoundation/sheeternetes-onprem), который размещает Deployments из книги на нодах, присылающих ему сигналы |
| `<release>-node-a`, `-b`, … | `demoNodes` имитаций kubelet (`hack/fake-kubelet.js`): они присылают сигналы, как `kubelet.sh`, и сообщают о каждом полученном поде, что он в состоянии Running, не запуская Docker |
| `<release>-api` | фасад API Kubernetes (`facade: true`), через который книгой управляют `kubectl` и `k9s` |

В секрете `<release>-sheet` лежат адрес API-сервера (`url`), его токен (`token`)
и пароль VNC (`vncPassword`). Чарт создаёт их сам, и ни один из них не проходит
через форму заказа. Ключи `url` и `token` такие же, как в секрете Google-таблицы,
поэтому `kubelet.sh` и фасад подключаются к этому кластеру так же.

## Лабораторная в книге

С `samples: true` в книге есть вкладка Lab: это первая из лабораторных работ в
браузере, перенесённая в Calc. Цель — пять подов nginx, шаги подсказывают, куда
что вписать, а ячейка `B9` проверяет результат: это формула над вкладкой Pods,
которую Calc пересчитывает всякий раз, когда в неё пишет API-сервер. Пока не
запущены пять подов nginx, она показывает `not yet: 3 of 5 nginx pods are Running`,
а потом `PASS`. `tools/calc-smoke.py` сначала отвечает неправильно (вписывает 5 в
число реплик redis: поды redis меняются, проверка остаётся на `not yet`), а потом
правильно (5 в `C2`: `PASS`).

## Два автора одной книги

Человек, который правит книгу в Calc, и API-сервер, который записывает в неё
состояние кластера, — два автора одного файла. LibreOffice держит открытый
документ в памяти и сохраняет его целиком. Если бы API-сервер переписывал файл на
диске, открытый документ этого бы не увидел, и следующее сохранение в Calc вернуло
бы устаревшую копию поверх изменений кластера.

Поэтому в файл пишет только LibreOffice. Он запускается со слушателем UNO на
`127.0.0.1:2002`, до которого могут дотянуться только контейнеры этого пода, а
API-сервер работает с `WORKBOOK=uno:/data/cluster.ods`: он читает и пишет ячейки
открытого документа через UNO и самого файла не касается.

* Каждый запрос API-сервер начинает с чтения живых ячеек. Число, вписанное в Calc,
  доходит до скедулера при следующем сигнале kubelet, сохранял кто-нибудь книгу
  или нет.
* Обратно API-сервер записывает только те ячейки, которые изменил сам после
  чтения в начале запроса. Ячейки, которые за это время правил человек, в их число
  не входят, поэтому их правки никогда не перезаписываются, а строки, которые
  API-сервер добавляет на вкладку Pods, сразу появляются в Calc.
* Записи API-сервера не становятся шагами отмены: Ctrl+Z в Calc отменяет то, что
  вписал человек, и кластер следует за восстановленным значением.
* Пока в документе есть несохранённые изменения, LibreOffice каждые 15 секунд
  сохраняет его в `/data/cluster.ods`. Если человек закроет документ, следующий
  запрос API-сервера откроет его снова.

Как это проверяли. На LibreOffice 24.2.7.2 из Ubuntu 24.04, то есть на тех пакетах,
из которых собран образ, скрипты из `deploy/calc/` запускались от uid 1000, а две
имитации kubelet присылали сигналы каждые 5 секунд. `tools/calc-smoke.py` открыл
noVNC в Chromium без экрана, ввёл пароль, перешёл через поле имени к
`$Deployments.C2` и вписал `5` вместо `3` у nginx. В двух прогонах подряд
API-сервер прочитал новое значение не позже чем через 0,1 с после Enter, а пять
подов nginx были в состоянии Running через 7,5 и 8,4 с. Ctrl+Z вернул `3`, и
кластер вернулся к трём подам. Затем redis масштабировали до 6 через API-сервер,
и копия вкладки Pods, сделанная в Calc (Ctrl+Shift+End, Ctrl+C, чтение из буфера
обмена noVNC), содержала строки с `redis-1` по `redis-6`. В этом чарте имитации
kubelet присылают сигналы каждые 10 секунд, поэтому здесь поды следуют за ячейкой
примерно за два сигнала. История отмены оставалась пустой, хотя сигналы переписывали
свои ячейки. Документ, закрытый через UNO, снова открылся при следующем запросе,
через 0,3 с. Книга сохранила `nginx` с шестью репликами после того, как
LibreOffice и API-сервер аварийно завершили и запустили заново, и LibreOffice
открыл её для записи, хотя завершённый процесс оставил свой файл блокировки.

Модульные тесты этого хранилища (`tests/test_unostore.py` в sheeternetes-onprem)
чередуют записи двух авторов в документе в памяти и включают отрицательный
контроль: без снимка, сделанного при чтении, то же чередование перезаписывает
правку человека.

## Почему такой LibreOffice в браузере

Каждый под каталога работает не от root, без capabilities и с профилем seccomp
`RuntimeDefault`. С такими настройками в тенанте Cozystack:

* `lscr.io/linuxserver/libreoffice` (KasmVNC) не запустился от uid 1000: его
  начальная настройка останавливается с `/run belongs to uid 0 instead of 1000,
  has insecure and/or unworkable permissions, and we're lacking the privileges to
  fix it`.
* `collabora/code:24.04.13.2.1` (Collabora Online) завершился с `Failed to spawn
  coolforkit` после `unshare failed: Operation not permitted`. С
  `security.capabilities=false` он запустился и ответил на `/hosting/discovery`,
  записав в журнал `Security: Running without the capability to enter a chroot
  jail is ill advised`. Кроме того, ему нужен WOPI-хост, который отдаёт ему файл при
  открытии документа и забирает файл обратно, когда Collabora его сохраняет, так
  что API-сервер снова стал бы вторым автором файла.
* LibreOffice из пакетов Ubuntu вместе с TigerVNC, `matchbox` и noVNC работает от
  uid 1000 с корневой файловой системой только для чтения и без capabilities, а
  его слушатель UNO даёт API-серверу сам открытый документ. Из этого собран образ
  `ghcr.io/sncfoundation/sheeternetes/calc` (`deploy/Containerfile.calc`).

## Как открыть

```bash
kubectl -n tenant-example get secret sheeternetes-calc-demo-sheet -o jsonpath='{.data.vncPassword}' | base64 -d; echo
kubectl -n tenant-example port-forward svc/sheeternetes-calc-demo 6080:80
```

Откройте `http://localhost:6080/` и введите пароль. Если задан `host`, та же
страница открывается через Ingress, и noVNC спрашивает там тот же пароль.
API-сервер доступен через сервис `<release>-apiserver` на порту 80 с токеном из
секрета; настоящие хосты с `kubelet.sh` подключаются к нему через `WEBAPP_URL` и
`TOKEN`. `kubectl` работает через фасад, как в приложении `sheeternetes`:

```bash
kubectl -n tenant-example get secret sheeternetes-calc-demo-kubeconfig -o jsonpath='{.data.kubeconfig}' | base64 -d > calc.kubeconfig
kubectl -n tenant-example port-forward svc/sheeternetes-calc-demo-api 6443 &
kubectl --kubeconfig calc.kubeconfig scale deployment nginx --replicas=4
```

## Параметры

| параметр | по умолчанию | что делает |
|---|---|---|
| `samples` | `true` | новая книга начинается с трёх реплик nginx и одной redis |
| `persistence.enabled` | `false` | хранить книгу на PersistentVolumeClaim (при удалении он сохраняется); если выключено, книга лежит в emptyDir, и после перезапуска начинается новая |
| `persistence.size` / `persistence.storageClass` | `1Gi` / `""` | размер и класс тома |
| `screen` | `1600x900` | размер экрана LibreOffice; браузер подгоняет его под окно |
| `host` / `ingressClassName` | `""` | внешнее имя страницы Calc и класс Ingress |
| `resources.cpu` / `resources.memory` | `1` / `1536Mi` | лимиты контейнера LibreOffice (запрашивает он 50m и 384Mi) |
| `demoNodes` | `3` | число имитаций kubelet; `0` — без них |
| `demoNodeCPU` / `demoNodeMemory` | `4000` / `8192` | их размер, в милли-ядрах и MiB |
| `facade` | `true` | фасад API Kubernetes |
| `images.calc` / `images.controlPlane` / `images.facade` | `…/calc`, `…/control-plane`, `…/kube-facade` | образы |
