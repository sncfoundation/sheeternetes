[Русская версия](README.ru.md)

# sheeternetes-handbook

The Sheeternetes documentation, served next to the cluster. The catalog's
application description has no field for a link to documentation, so the
handbook comes as a part of the environment.

By default it serves the `web` image, where `tools/build-handbook.py` has
built every section of the main README and every file of `docs/` into a
chapter: `/handbook/` in English, `/ru/handbook/` in Russian. With `image: ""`
it serves the `pages` from values on stock unprivileged nginx instead; the text
of a page is escaped, not executed.

| parameter | default | what it does |
|---|---|---|
| `image` | `ghcr.io/sncfoundation/sheeternetes/web:…` | image with the built handbook |
| `title` | `Sheeternetes handbook` | front page title for `pages` |
| `pages` | `[]` | pages: `name`, `title`, `body` (used when `image` is empty) |
| `replicas` | `1` | number of replicas |
| `host` / `ingressClassName` | `""` | external host name and Ingress class |
| `baseImage` | `nginxinc/nginx-unprivileged:1.27-alpine` | server for `pages` |
