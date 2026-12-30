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
| `calc` | `false` | ставить также Sheeternetes Calc, кластер в книге LibreOffice Calc |
| `mode` | `demo` | `demo` или `google` |
| `sheetSecret` | `""` | google: секрет с ключами `url` и `token` |
| `cluster` | `""` | Kubernetes тенанта, к которому таблица подключится нодой |
| `labsHost` / `handbookHost` / `calcHost` / `ingressClassName` | `""` | внешние имена хостов |
| `artifactPrefix` / `artifactNamespace` | `sncf-sheeternetes-default` / `cozy-system` | куда ведут ссылки |
