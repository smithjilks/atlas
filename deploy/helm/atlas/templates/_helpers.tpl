{{/* Labels shared by everything in the release. */}}
{{- define "atlas.labels" -}}
app.kubernetes.io/part-of: atlas
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end }}

{{/* Selector labels for one component: (dict "name" "core" "root" $) */}}
{{- define "atlas.selector" -}}
app.kubernetes.io/name: {{ .name }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
{{- end }}

{{/* The Secret every component reads its credentials from. */}}
{{- define "atlas.secretName" -}}
{{- .Values.existingSecret | default "atlas-secrets" }}
{{- end }}

{{/* An environment variable taken from the Secret. */}}
{{- define "atlas.secretEnv" -}}
- name: {{ .key }}
  valueFrom:
    secretKeyRef:
      name: {{ include "atlas.secretName" .root }}
      key: {{ .key }}
{{- end }}

{{/* A PersistentVolumeClaim template for a store's StatefulSet. */}}
{{- define "atlas.volumeClaim" -}}
volumeClaimTemplates:
  - metadata:
      name: data
    spec:
      accessModes: [ReadWriteOnce]
      {{- with .root.Values.deps.storageClass }}
      storageClassName: {{ . }}
      {{- end }}
      resources:
        requests:
          storage: {{ .size }}
{{- end }}

{{/* Waits until each "host:port" accepts connections. */}}
{{- define "atlas.waitFor" -}}
{{- if .targets }}
initContainers:
  - name: wait-for-dependencies
    image: {{ .root.Values.waitImage }}
    command:
      - /bin/sh
      - -c
      - |
        for target in {{ join " " .targets }}; do
          until nc -z -w 2 "${target%%:*}" "${target##*:}"; do echo "waiting for $target"; sleep 3; done
        done
    securityContext:
      allowPrivilegeEscalation: false
      capabilities: {drop: [ALL]}
{{- end }}
{{- end }}
