# Таблица (шесть вкладок)

- **Deployments** — *её правите вы.* `name, image, replicas, cpu_req (милликоры), mem_req (МиБ), command, node_selector, tolerations`
- **Nodes** — её пишут kubelet'ы: ёмкость, использование, `status`, `last_heartbeat`; вы можете править `schedulable` (cordon), `labels`, `taints`
- **Pods** — её пишет цикл управления: `phase` (Pending → Scheduled → Running → Terminating → Deleted), нода, идентификатор контейнера, а также столбец `chosen`, где каждый под размещает формула
- **Events** — журнал решений о размещении, масштабировании и вытеснении
- **Logs** — последние строки каждого работающего пода, которые присылают kubelet'ы (`kubectl logs`)
- **Autoscale** — *первые четыре столбца правите вы*; формулы вычисляют желаемое число реплик (это HPA)

Со скриптовыми подами (о них ниже) появляется ещё несколько вкладок: **Volumes**
(реестр Sheetstor), скрытая вкладка `sheetstor-<volume>` для каждого тома,
скрытые вкладки `table-<deployment>-<name>` и **Runtime** (время работы
триггеров за день).
