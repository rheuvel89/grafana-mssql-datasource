# Kubernetes / Workload Replicas

Grafana dashboard for kube-prometheus-stack showing desired vs ready replicas
for Deployments and StatefulSets, now and over time. Data comes from
kube-state-metrics.

| File | Purpose |
| --- | --- |
| `dashboard.json` | Import in Grafana (Dashboards → New → Import) |
| `configmap.yaml` | Same dashboard as a ConfigMap for the kube-prometheus-stack Grafana sidecar |
| `generate.py` | Generates both files: `python3 generate.py .` |

## Install via sidecar

```bash
kubectl apply -n monitoring -f configmap.yaml
```

Use the namespace your kube-prometheus-stack release runs in. The sidecar picks
up ConfigMaps labelled `grafana_dashboard: "1"`.
