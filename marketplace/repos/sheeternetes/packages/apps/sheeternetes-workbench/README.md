[Русская версия](README.ru.md)

# sheeternetes-workbench

One install, three parts: Sheeternetes, its labs and its handbook, and with
`calc: true` a fourth, Sheeternetes Calc. The parts
are not copies: the chart renders a `HelmRelease` for each component of this
repository by its artifact name, `<source>-<variant>-<component>`:

```
sncf-sheeternetes-default-sheeternetes
sncf-sheeternetes-default-sheeternetes-lab
sncf-sheeternetes-default-sheeternetes-handbook
sncf-sheeternetes-default-sheeternetes-calc
```

| parameter | default | what it does |
|---|---|---|
| `orchestrator` / `labs` / `handbook` | `true` | which parts to install |
| `calc` | `false` | also install Sheeternetes Calc, the cluster in a LibreOffice Calc workbook |
| `mode` | `demo` | `demo` or `google` |
| `sheetSecret` | `""` | google: Secret with the keys `url` and `token` |
| `cluster` | `""` | a tenant Kubernetes to join the Sheet to as a node |
| `labsHost` / `handbookHost` / `calcHost` / `ingressClassName` | `""` | external host names |
| `artifactPrefix` / `artifactNamespace` | `sncf-sheeternetes-default` / `cozy-system` | where the references point |
