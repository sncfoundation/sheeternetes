{{- define "sheeternetes-lab.labels" -}}
app.kubernetes.io/name: sheeternetes-lab
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}
