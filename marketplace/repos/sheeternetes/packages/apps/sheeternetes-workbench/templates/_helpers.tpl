{{- define "sheeternetes-workbench.labels" -}}
app.kubernetes.io/name: sheeternetes-workbench
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- /* Reference to the artifact of a component of this same repository. */ -}}
{{- define "sheeternetes-workbench.artifact" -}}
{{- printf "%s-%s" .root.Values.artifactPrefix .component -}}
{{- end }}

{{- define "sheeternetes-workbench.release" -}}
apiVersion: helm.toolkit.fluxcd.io/v2
kind: HelmRelease
metadata:
  name: {{ .root.Release.Name }}-{{ .suffix }}
  labels:
    {{- include "sheeternetes-workbench.labels" .root | nindent 4 }}
    {{- /* A tenant release goes to the tenant helm-controller; where
           flux-shard-operator runs, its webhook rewrites the key to the
           tenant's shard. */}}
    sharding.fluxcd.io/key: tenants
spec:
  chartRef:
    kind: ExternalArtifact
    name: {{ include "sheeternetes-workbench.artifact" (dict "root" .root "component" .component) | quote }}
    namespace: {{ .root.Values.artifactNamespace | quote }}
  interval: 5m
  timeout: 10m
  install: { remediation: { retries: 3 } }
  upgrade: { remediation: { retries: 3 } }
  values: {{- toYaml .values | nindent 4 }}
{{- end }}
