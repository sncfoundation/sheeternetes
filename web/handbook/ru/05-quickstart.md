# Быстрый старт

## 1. Control plane (Apps Script)

1. Создайте **пустую** таблицу Google.
2. Откройте **Расширения → Apps Script** и вставьте [`Code.gs`](https://github.com/sncfoundation/sheeternetes/blob/master/Code.gs).
3. Задайте вверху `TOKEN` — что-нибудь секретное. Для восстановления после
   аварии включите расширенную службу Drive (*Службы → Drive API*, v3) или
   включите показ `appsscript.json` в настройках редактора и вставьте
   [`appsscript.json`](https://github.com/sncfoundation/sheeternetes/blob/master/appsscript.json).
4. Один раз запустите `setup()` (дайте разрешения, когда их попросят; это ваш
   собственный скрипт, поэтому на экране «Google не проверил это приложение»
   выберите *Дополнительные настройки → Перейти к …*). Пустая таблица
   превратится в полную структуру: четыре вкладки с заголовками, два примера
   Deployment и минутный триггер сверки.
5. **Начать развёртывание → Новое развёртывание → Веб-приложение**, *Запуск от
   имени: Я*, *Кто имеет доступ: Все*. Скопируйте адрес `/exec` (он кончается
   на `/exec`, а не на `/dev`).

## 2. Командная строка

```bash
cat > .skctl.env <<EOT
WEBAPP_URL=https://script.google.com/macros/s/XXXX/exec
TOKEN=your-secret
EOT
chmod +x skctl kubelet.sh local-cluster.sh lab/tour.sh
```

## 3. Ноды

На любом хосте Docker (нужны `bash curl jq docker`):

```bash
WEBAPP_URL=... TOKEN=... NODE_NAME=node-a CPU_TOTAL=4000 MEM_TOTAL=8192 ./kubelet.sh
```

Или изобразите кластер из трёх нод на одной машине:

```bash
./local-cluster.sh          # запускает node-a/b/c как kubelet'ы в фоне
./skctl get nodes
```

## 4. Управление

```bash
./skctl get nodes
./skctl apply lab/hello-web.json
./skctl get pods
./skctl scale whoami 6
./skctl get events
```
