[English version](README.md)

# sheeternetes-workbench

Одна установка, три части: Sheeternetes, его лабораторные и справочник. Части
не копируются: чарт создаёт `HelmRelease` для каждого компонента этого
репозитория по имени его артефакта, `<source>-<variant>-<component>`:

```
sncf-sheeternetes-default-sheeternetes
sncf-sheeternetes-default-sheeternetes-lab
sncf-sheeternetes-default-sheeternetes-handbook
```

| параметр | по умолчанию | что делает |
|---|---|---|
| `orchestrator` / `labs` / `handbook` | `true` | какие части ставить |
| `mode` | `demo` | `demo` или `google` |
| `sheetSecret` | `""` | google: секрет с ключами `url` и `token` |
| `cluster` | `""` | Kubernetes тенанта, к которому таблица подключится нодой |
| `labsHost` / `handbookHost` / `ingressClassName` | `""` | внешние имена хостов |
| `artifactPrefix` / `artifactNamespace` | `sncf-sheeternetes-default` / `cozy-system` | куда ведут ссылки |
