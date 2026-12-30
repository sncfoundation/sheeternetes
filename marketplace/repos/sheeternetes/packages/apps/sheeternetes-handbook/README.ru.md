[English version](README.md)

# sheeternetes-handbook

Документация Sheeternetes, которая открывается рядом с кластером. В описании
приложения каталога нет поля для ссылки на документацию, поэтому справочник
приходит как часть окружения.

По умолчанию он раздаёт образ `web`, в который `tools/build-handbook.py` собрал
главы из каждого раздела основного README и каждого файла `docs/`:
`/handbook/` на английском, `/ru/handbook/` на русском. С `image: ""` он вместо
этого раздаёт страницы `pages` из values на обычном непривилегированном nginx;
текст страницы экранируется и не исполняется.

| параметр | по умолчанию | что делает |
|---|---|---|
| `image` | `ghcr.io/sncfoundation/sheeternetes/web:…` | образ с собранным справочником |
| `title` | `Sheeternetes handbook` | заголовок главной страницы для `pages` |
| `pages` | `[]` | страницы: `name`, `title`, `body` (когда `image` пуст) |
| `replicas` | `1` | число реплик |
| `host` / `ingressClassName` | `""` | внешнее имя хоста и класс Ingress |
| `baseImage` | `nginxinc/nginx-unprivileged:1.27-alpine` | сервер для `pages` |
