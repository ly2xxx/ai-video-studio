{{- define "studio.selector" -}}
app.kubernetes.io/name: ai-video-studio
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end }}

{{- define "studio.labels" -}}
{{ include "studio.selector" . }}
app.kubernetes.io/version: {{ .root.Values.images.tag | default .root.Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .root.Release.Service }}
helm.sh/chart: {{ .root.Chart.Name }}-{{ .root.Chart.Version }}
{{- end }}

{{- define "studio.image" -}}
{{- $image := index .root.Values.images .component -}}
{{ required (printf "images.%s.repository is missing: `make helm-values` writes it" .component) $image.repository }}:{{ .root.Values.images.tag | default .root.Chart.AppVersion }}
{{- end }}

{{- /* Every pod of the chart runs as this: nobody special, with nothing extra. `uid` is the image's own user. */ -}}
{{- define "studio.podSecurity" -}}
runAsNonRoot: true
runAsUser: {{ . }}
runAsGroup: {{ . }}
fsGroup: {{ . }}
fsGroupChangePolicy: OnRootMismatch
seccompProfile: { type: RuntimeDefault }
{{- end }}

{{- define "studio.containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: { drop: [ALL] }
{{- end }}

{{- /* The names that the web server and the API answer to. */ -}}
{{- define "studio.hosts" -}}
{{- $hosts := .Values.frontend.hosts }}
{{- if .Values.ingress.enabled }}{{ $hosts = append $hosts .Values.ingress.host }}{{ end }}
{{- join " " $hosts }}
{{- end }}

{{- define "studio.probes" -}}
startupProbe:
  httpGet: { path: /healthz, port: http }
  periodSeconds: 2
  failureThreshold: 60
livenessProbe:
  httpGet: { path: /healthz, port: http }
  periodSeconds: 10
  timeoutSeconds: 5
readinessProbe:
  httpGet: { path: /readyz, port: http }
  periodSeconds: 5
  timeoutSeconds: 5
{{- end }}

{{- /* The database alone. libpq finds the password in PGPASSWORD, so it may have any characters. */ -}}
{{- define "studio.databaseEnv" -}}
{{- if .Values.inClusterPostgres.enabled -}}
- name: STUDIO_DATABASE_URL
  value: postgresql+psycopg://studio@{{ .Release.Name }}-postgres:5432/studio
- name: PGPASSWORD
  valueFrom:
    secretKeyRef: { name: {{ .Values.inClusterPostgres.existingSecret }}, key: password }
{{- else -}}
- name: STUDIO_DATABASE_URL
  valueFrom:
    secretKeyRef: { name: {{ .Values.externalDatabase.existingSecret }}, key: url }
{{- end }}
{{- end }}

{{- /* What the API and the worker both know. */ -}}
{{- define "studio.env" -}}
{{ include "studio.databaseEnv" . }}
- name: STUDIO_REDIS_URL
{{- if .Values.inClusterRedis.enabled }}
  value: redis://{{ .Release.Name }}-redis:6379/0
{{- else }}
  valueFrom:
    secretKeyRef: { name: {{ .Values.externalRedis.existingSecret }}, key: url }
{{- end }}
- name: STUDIO_S3_BUCKET
  value: {{ .Values.storage.bucket | quote }}
- name: STUDIO_S3_REGION
  value: {{ .Values.storage.region | quote }}
- name: STUDIO_S3_ENDPOINT_URL
  value: {{ .Values.storage.endpointUrl | quote }}
- name: STUDIO_S3_PUBLIC_ENDPOINT_URL
  value: {{ .Values.storage.publicEndpointUrl | quote }}
- name: STUDIO_EMBEDDING_PROFILE
  value: {{ .Values.models.embeddingProfile | quote }}
- name: STUDIO_OTLP_ENDPOINT
  value: {{ .Values.otlpEndpoint | quote }}
{{- if .Values.auth.existingSecret }}
- name: STUDIO_API_TOKEN
  valueFrom:
    secretKeyRef: { name: {{ .Values.auth.existingSecret }}, key: api-token }
{{- end }}
{{- end }}

{{- define "studio.modelKeys" -}}
{{- with .Values.models.existingSecret }}
envFrom:
  - secretRef: { name: {{ . }} }
{{- end }}
{{- end }}

{{- /* The migration comes first: new code must not meet an old database. */ -}}
{{- define "studio.waitForSchema" -}}
- name: wait-for-schema
  image: {{ include "studio.image" . }}
  imagePullPolicy: {{ .root.Values.images.pullPolicy }}
  command: ["python", "-m", "studio.migrate", "--wait"]
  env: {{- include "studio.databaseEnv" .root | nindent 4 }}
  securityContext: {{- include "studio.containerSecurity" . | nindent 4 }}
  resources:
    requests: { cpu: 10m, memory: 128Mi }
    limits: { memory: 256Mi }
{{- end }}
