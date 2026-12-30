{{- define "sheeternetes-calc.labels" -}}
app.kubernetes.io/name: sheeternetes-calc
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "sheeternetes-calc.selector" -}}
app.kubernetes.io/name: sheeternetes-calc
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end }}

{{- /* The Secret with the apiserver URL, its token and the VNC password. */ -}}
{{- define "sheeternetes-calc.secret" -}}
{{- printf "%s-sheet" .Release.Name -}}
{{- end }}

{{- /* A random value that survives upgrades: the one already in the Secret, if there is one. */ -}}
{{- define "sheeternetes-calc.random" -}}
{{- $old := lookup "v1" "Secret" .root.Release.Namespace .name -}}
{{- if and $old $old.data (index $old.data .key) -}}
{{- index $old.data .key | b64dec -}}
{{- else -}}
{{- randAlphaNum (int .length) -}}
{{- end -}}
{{- end }}

{{- define "sheeternetes-calc.podSecurity" -}}
runAsNonRoot: true
runAsUser: 1000
runAsGroup: 1000
fsGroup: 1000
seccompProfile: { type: RuntimeDefault }
{{- end }}

{{- define "sheeternetes-calc.securityContext" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: { drop: ["ALL"] }
{{- end }}
