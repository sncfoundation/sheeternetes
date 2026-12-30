{{- define "sheeternetes.labels" -}}
app.kubernetes.io/name: sheeternetes
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "sheeternetes.selector" -}}
app.kubernetes.io/name: sheeternetes
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end }}

{{- /* The Secret with the url and token of the Sheet: generated in demo mode, the user's own in google mode. */ -}}
{{- define "sheeternetes.sheetSecret" -}}
{{- if eq .Values.mode "demo" -}}
{{- printf "%s-sheet" .Release.Name -}}
{{- else -}}
{{- required "sheeternetes: google mode needs sheetSecret, the name of a Secret with the keys url and token" .Values.sheetSecret -}}
{{- end -}}
{{- end }}

{{- /* A random token that survives upgrades: the one already in the Secret, if there is one. */ -}}
{{- define "sheeternetes.token" -}}
{{- $old := lookup "v1" "Secret" .root.Release.Namespace .name -}}
{{- if and $old $old.data (index $old.data .key) -}}
{{- index $old.data .key | b64dec -}}
{{- else -}}
{{- randAlphaNum 40 -}}
{{- end -}}
{{- end }}

{{- define "sheeternetes.sheetEnv" -}}
- name: SHEET_URL
  valueFrom: { secretKeyRef: { name: {{ include "sheeternetes.sheetSecret" . | quote }}, key: url } }
- name: SHEET_TOKEN
  valueFrom: { secretKeyRef: { name: {{ include "sheeternetes.sheetSecret" . | quote }}, key: token } }
{{- end }}

{{- define "sheeternetes.securityContext" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: { drop: ["ALL"] }
{{- end }}
