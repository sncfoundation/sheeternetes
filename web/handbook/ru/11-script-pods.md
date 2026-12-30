# Скриптовые поды: без Docker, без kubelet, без компьютера

Последней инфраструктурой, которая ещё была нужна Sheeternetes, оставался
чужой компьютер. Теперь не нужен и он. Deployment с `runtime: script` — это
модуль JavaScript, который хранится в таблице и исполняется собственным
проектом Apps Script кластера. Control plane — таблица, хранилище — таблица, и
вычисления — скрипт таблицы.

```json
{ "deployments": [{
    "name": "hello", "runtime": "script", "image": "sheetstor://code/hello.js",
    "replicas": 1, "schedule": "*/2 * * * *",
    "env": "{\"GREETING\": \"hello, from a cell\"}", "volumes": "media:ro" }] }
```

```js
exports.handle = function (event, env) {          // schedule | webhook | run
  const s = env.state.get();
  if (event.type === 'webhook') env.once('hook:' + event.json.id, () => { s.hooks = (s.hooks || 0) + 1; });
  return s;
};
```

- **Это нода.** `setup()` регистрирует проект как ноду `apps-script` с меткой и
  taint `NoSchedule` `runtime=script`; скедулер на формулах размещает там
  скриптовые поды и никогда — поды Docker. Реплики, плавные обновления,
  `scale 0` (пауза) и Events работают без изменений.
- **События:** слоты расписания cron (срабатывают один раз и только один, даже когда
  триггеры запаздывают или накладываются), вебхуки по адресу
  `<exec URL>?pod=<deployment>&key=…` (HTTP 200 через `HtmlService`; 302, когда
  отправителю надо доставить повторно) и
  `skctl run <deployment> -- <fn> <args>`.
- **Одновременно выполняется один вызов**, и каждый — транзакция над документом
  состояния пода; сбои откатываются, перезапуски считаются, а повторы
  откладываются (`CrashLoopBackOff`).
- **Sheetstor на ячейках:** тома — это вкладки с кусками base64, которые
  укладываются в предел ячейки в 50 000 символов, проверяются по sha256 и
  записываются с копированием при записи и атомарной сменой указателя; тома
  `ro` — для медиа. Код подов тоже лежит на томе.
- **Секреты** хранятся в Script Properties, никогда в ячейке, и вымарываются из
  журналов, Events и ответов API.
- **Таблицы только для дописывания** — для данных, которые приходят всплесками;
  `env.sleepUntil` — для простоя, который ничего не стоит; вкладка `Runtime`
  показывает, сколько из суточного бюджета триггеров в 90 минут уже израсходовано.

```bash
skctl volume create code && skctl volume put code hello.js lab/script-pods/hello.js
skctl volume create media --ro && skctl volume put media pixel.gif lab/script-pods/pixel.gif
skctl apply lab/script-pods/hello.json
skctl get scripts
skctl run hello -- pixel
curl -sL -X POST "$(skctl webhook hello)" -d '{"id": 1}'
skctl logs hello
```

Вся модель, её гарантии и пределы описаны в главе «Скриптовые поды и Sheetstor на ячейках»
в конце справочника.
