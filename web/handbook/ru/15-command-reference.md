# Справочник команд

**`skctl`** (командная строка)

| Команда | Что делает |
| --- | --- |
| `skctl get pods\|nodes\|deployments\|events` | читает состояние |
| `skctl apply <file.json>` | создаёт или обновляет Deployment (наш `kubectl apply -f`) |
| `skctl scale <deployment> <n>` | меняет число реплик |
| `skctl delete <deployment>` | удаляет Deployment |
| `skctl cordon\|uncordon <node>` | прекращает или возобновляет размещение новых подов на ноде |
| `skctl autoscale <deployment> --cpu-percent N --min N --max N` | добавляет или обновляет строку вкладки Autoscale |
| `skctl get hpa` | вкладка Autoscale с вычисленными столбцами |
| `skctl revisions` | история версий таблицы |
| `skctl restore --revision <id> \| --at <time> [--tabs …] [--dry-run]` | откатывает желаемое состояние |
| `skctl tour` | демонстрация с подсказками |
| `skctl selftest [--locale en_US,ru_RU] [--keep]` | control plane на черновых таблицах Google для каждой локали |
| `skctl get budget` | время триггеров за день: такты, простые такты, полные проходы, сверки |
| `skctl get scripts\|volumes\|secrets` | скриптовые поды, тома Sheetstor, имена секретов |
| `skctl volume create <name> [--ro]` / `ls [<name>]` / `put <name> <path> <file>` / `get <name> <path> [<file>]` / `rm <name> <path>` / `delete <name>` | тома Sheetstor в ячейках |
| `skctl secret set <name> KEY=VALUE…` (`KEY=-` читает stdin) / `ls` / `rm <name>` | секреты в Script Properties |
| `skctl run <deployment> [-- <fn> <args…>]` | разовый вызов скриптового пода |
| `skctl logs <pod\|deployment> [--previous]` | журнал пода (или тот, что был до последнего сбоя) |
| `skctl webhook <deployment> [--rotate]` | адрес вебхука скриптового пода |

**API-сервер** (веб-приложение Apps Script, HTTP)

- `GET  ?token=&kind=pods|nodes|deployments|events|logs[&name=]` — читает состояние
- `POST {action:"heartbeat", node, ip, cpu_total, pods:[…]}` — синхронизация kubelet
- `POST {action:"apply|scale|delete", …}` — операции управления
- `POST {action:"cordon|uncordon", name}` — размещение на ноде
- `GET ?token=&kind=revisions` — история версий в Drive
- `POST {action:"restore", revision|at, tabs?, dryRun?}` — откат вкладок к ревизии
- `POST {action:"volumeCreate|volumePut|volumeGet|volumeRm|volumeDelete", …}`, `GET ?kind=volumes|files` — Sheetstor
- `POST {action:"run|secretSet|secretDelete|webhook", …}`, `GET ?kind=scripts|secrets` — скриптовые поды
- `POST ?pod=<deployment>&key=<key>` — вебхук скриптового пода (тело любое)

**Функции Apps Script** (запускаются из редактора): `setup()`, `ensureTabs()`
(обновляет столбцы старой таблицы), `reconcile()`, `schedulerFormula()`,
`listRevisions()`, `simulate()`, `simulateNodeFailure()`.

**На хосте kubelet выполняет обычные команды Docker:** `docker ps`,
`docker run -d`, `docker rm -f` и подключает каждый под к общей сети
`sheeternetes` с именем его Deployment в качестве псевдонима DNS (Sheetlium).
`command` пода выполняется внутри контейнера как `sh -c "<command>"`.

**Sheetlux CD** (GitOps): `./sheetlux <dir>` следит за каталогом манифестов и
применяет их при изменении: источник истины — Git. Благодаря Sheetlium к любому
Deployment можно обратиться из другого пода по адресу `http://<deployment-name>/`.
