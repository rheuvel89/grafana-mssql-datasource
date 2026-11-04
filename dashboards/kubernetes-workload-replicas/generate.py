import json, sys
out = sys.argv[1]
DS = {"type": "prometheus", "uid": "${datasource}"}

KINDS = {
  "deployment": dict(title="Deployments", label="deployment", var="$deployment",
    desired="kube_deployment_spec_replicas",
    cols=[("Ready","kube_deployment_status_replicas_ready"),
          ("Available","kube_deployment_status_replicas_available"),
          ("Up-to-date","kube_deployment_status_replicas_updated")]),
  "statefulset": dict(title="StatefulSets", label="statefulset", var="$statefulset",
    desired="kube_statefulset_replicas",
    cols=[("Ready","kube_statefulset_status_replicas_ready"),
          ("Current","kube_statefulset_status_replicas_current"),
          ("Up-to-date","kube_statefulset_status_replicas_updated")]),
}

def sel(k, metric):
    K = KINDS[k]
    return (f'max by (cluster, namespace, {K["label"]}) ({metric}{{cluster=~"$cluster", '
            f'namespace=~"$namespace", {K["label"]}=~"{K["var"]}"}})')

def desired(k): return sel(k, KINDS[k]["desired"])
def ready(k): return sel(k, KINDS[k]["cols"][0][1])
def missing(k): return f'clamp_min({desired(k)} - {ready(k)}, 0)'

def tgt(expr, ref, legend="__auto", instant=False, fmt="time_series"):
    t = {"datasource": DS, "expr": expr, "refId": ref, "legendFormat": legend,
         "range": not instant, "instant": instant, "format": fmt}
    return t

pid = [0]
def nid():
    pid[0] += 1; return pid[0]

def row(title, y):
    return {"type": "row", "title": title, "id": nid(), "collapsed": False,
            "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []}

def stat(title, expr, x, y, desc, bad_red=False, unit="none", thresholds=None):
    steps = thresholds or ([{"color": "green", "value": None}, {"color": "red", "value": 1}] if bad_red
                           else [{"color": "blue", "value": None}])
    return {"type": "stat", "title": title, "id": nid(), "description": desc, "datasource": DS,
            "gridPos": {"h": 4, "w": 4, "x": x, "y": y},
            "targets": [tgt(expr, "A", instant=True)],
            "fieldConfig": {"defaults": {"unit": unit, "decimals": 0 if unit == "none" else 1,
                                         "thresholds": {"mode": "absolute", "steps": steps},
                                         "color": {"mode": "thresholds"}}, "overrides": []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                        "colorMode": "background" if (bad_red or thresholds) else "value",
                        "graphMode": "none", "textMode": "value", "justifyMode": "center"}}

def table(k, y):
    K = KINDS[k]
    refs = "ABCDEFG"
    targets = [tgt(desired(k), "A", instant=True, fmt="table")]
    names = {"Value #A": "Desired"}
    for i, (name, metric) in enumerate(K["cols"]):
        r = refs[i + 1]
        targets.append(tgt(sel(k, metric), r, instant=True, fmt="table"))
        names[f"Value #{r}"] = name
    mref = refs[len(K["cols"]) + 1]
    targets.append(tgt(missing(k), mref, instant=True, fmt="table"))
    names[f"Value #{mref}"] = "Missing"
    order = ["cluster", "namespace", K["label"]] + list(names.values())
    return {"type": "table", "title": f"{K['title']} — current replicas", "id": nid(), "datasource": DS,
            "description": "Current replica counts. 'Missing' = desired − ready; red rows need attention. Sorted by Missing.",
            "gridPos": {"h": 10, "w": 24, "x": 0, "y": y}, "targets": targets,
            "transformations": [
                {"id": "merge", "options": {}},
                {"id": "organize", "options": {
                    "excludeByName": {"Time": True},
                    "renameByName": {**names, "cluster": "Cluster", "namespace": "Namespace",
                                     K["label"]: K["title"][:-1]},
                    "indexByName": {n: i for i, n in enumerate(["Time"] + order)}}},
                {"id": "sortBy", "options": {"sort": [{"field": "Missing", "desc": True}]}}],
            "fieldConfig": {"defaults": {"custom": {"align": "auto", "filterable": True,
                                                    "cellOptions": {"type": "auto"}},
                                         "thresholds": {"mode": "absolute", "steps": [{"color": "text", "value": None}]}},
                            "overrides": [
                {"matcher": {"id": "byName", "options": "Missing"},
                 "properties": [{"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}},
                                {"id": "color", "value": {"mode": "thresholds"}},
                                {"id": "thresholds", "value": {"mode": "absolute", "steps": [
                                    {"color": "green", "value": None}, {"color": "red", "value": 1}]}},
                                {"id": "custom.width", "value": 110}]},
                {"matcher": {"id": "byName", "options": "Desired"},
                 "properties": [{"id": "mappings", "value": [{"type": "value", "options": {
                     "0": {"text": "0 (scaled down)", "color": "blue", "index": 0}}}]},
                                {"id": "custom.cellOptions", "value": {"type": "color-text"}}]},
                {"matcher": {"id": "byRegexp", "options": "^(Ready|Available|Current|Up-to-date)$"},
                 "properties": [{"id": "custom.width", "value": 110}]},
            ]},
            "options": {"showHeader": True, "cellHeight": "sm",
                        "footer": {"show": False, "reducer": ["sum"], "fields": ""}}}

def timeline(k, y):
    K = KINDS[k]
    expr = (f'{missing(k)} and {desired(k)} > 0\nor\n({desired(k)} == 0) - 1')
    return {"type": "state-timeline", "title": f"{K['title']} — readiness over time", "id": nid(), "datasource": DS,
            "description": "Green = all desired replicas ready. Red = number of replicas missing (desired − ready). Blue = scaled to 0.",
            "gridPos": {"h": 10, "w": 24, "x": 0, "y": y},
            "targets": [tgt(expr, "A", legend="{{namespace}}/{{" + K["label"] + "}}")],
            "interval": "1m", "maxDataPoints": 200,
            "fieldConfig": {"defaults": {
                "color": {"mode": "thresholds"},
                "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "red", "value": 1}]},
                "mappings": [
                    {"type": "value", "options": {"0": {"text": "Ready", "color": "green", "index": 0},
                                                  "-1": {"text": "Scaled to 0", "color": "blue", "index": 1}}}],
                "custom": {"fillOpacity": 80, "lineWidth": 0}}, "overrides": []},
            "options": {"showValue": "auto", "mergeValues": True, "alignValue": "left", "rowHeight": 0.85,
                        "legend": {"showLegend": False}, "tooltip": {"mode": "single", "sort": "none"}}}

def series(k, y):
    K = KINDS[k]
    lg = "{{namespace}}/{{" + K["label"] + "}}"
    return {"type": "timeseries", "title": f"{K['title']} — desired vs ready", "id": nid(), "datasource": DS,
            "description": f"Dashed = desired, solid = ready. Narrow down with the {K['title'][:-1].lower()} variable at the top.",
            "gridPos": {"h": 9, "w": 24, "x": 0, "y": y},
            "targets": [tgt(desired(k), "A", legend=lg + " desired"), tgt(ready(k), "B", legend=lg + " ready")],
            "fieldConfig": {"defaults": {"unit": "none", "decimals": 0, "min": 0,
                                         "color": {"mode": "palette-classic"},
                                         "custom": {"drawStyle": "line", "lineInterpolation": "stepAfter",
                                                    "lineWidth": 2, "fillOpacity": 0, "showPoints": "never",
                                                    "spanNulls": False}},
                            "overrides": [{"matcher": {"id": "byRegexp", "options": ".* desired$"},
                                           "properties": [{"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}},
                                                          {"id": "custom.lineWidth", "value": 1}]}]},
            "options": {"legend": {"displayMode": "table", "placement": "right", "calcs": ["lastNotNull", "min"],
                                   "showLegend": True},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}

panels = [row("Overview", 0)]
d, s = "deployment", "statefulset"
panels += [
  stat("Deployments", f"count({desired(d)})", 0, 1, "Number of deployments matching the filters."),
  stat("Deployments not ready", f"count({desired(d)} - {ready(d)} > 0) or vector(0)", 4, 1,
       "Deployments with fewer ready replicas than desired.", bad_red=True),
  stat("StatefulSets", f"count({desired(s)})", 8, 1, "Number of statefulsets matching the filters."),
  stat("StatefulSets not ready", f"count({desired(s)} - {ready(s)} > 0) or vector(0)", 12, 1,
       "StatefulSets with fewer ready replicas than desired.", bad_red=True),
  stat("Missing replicas", f"(sum({missing(d)}) or vector(0)) + (sum({missing(s)}) or vector(0))", 16, 1,
       "Total replicas desired but not ready, across deployments and statefulsets.", bad_red=True),
  stat("Replicas ready", f"((sum({ready(d)}) or vector(0)) + (sum({ready(s)}) or vector(0))) / ((sum({desired(d)}) or vector(0)) + (sum({desired(s)}) or vector(0)))", 20, 1,
       "Ready replicas as a share of desired replicas, across deployments and statefulsets.", unit="percentunit",
       thresholds=[{"color": "red", "value": None}, {"color": "orange", "value": 0.9}, {"color": "green", "value": 1}]),
]
y = 5
for k in (d, s):
    panels.append(row(KINDS[k]["title"], y)); y += 1
    panels.append(table(k, y)); y += 10
    panels.append(timeline(k, y)); y += 10
    panels.append(series(k, y)); y += 9

def qvar(name, label, query, hide=0):
    return {"type": "query", "name": name, "label": label, "datasource": DS,
            "query": {"query": query, "refId": "PrometheusVariableQueryEditor-VariableQuery", "qryType": 1},
            "definition": query, "refresh": 2, "multi": True, "includeAll": True, "allValue": ".*",
            "current": {"selected": True, "text": ["All"], "value": ["$__all"]},
            "sort": 1, "hide": hide, "regex": "", "options": []}

dash = {
  "title": "Kubernetes / Workload Replicas",
  "uid": "k8s-workload-replicas",
  "description": "Desired vs ready replicas for Deployments and StatefulSets (kube-state-metrics).",
  "tags": ["kubernetes", "kube-state-metrics"],
  "editable": True, "graphTooltip": 1, "refresh": "30s", "schemaVersion": 39,
  "time": {"from": "now-24h", "to": "now"}, "timezone": "browser",
  "links": [], "annotations": {"list": []},
  "templating": {"list": [
    {"type": "datasource", "name": "datasource", "label": "Data source", "query": "prometheus",
     "current": {}, "hide": 0, "refresh": 1, "regex": "", "options": []},
    qvar("cluster", "Cluster", "label_values(kube_pod_info, cluster)"),
    qvar("namespace", "Namespace",
         'label_values({__name__=~"kube_deployment_spec_replicas|kube_statefulset_replicas", cluster=~"$cluster"}, namespace)'),
    qvar("deployment", "Deployment",
         'label_values(kube_deployment_spec_replicas{cluster=~"$cluster", namespace=~"$namespace"}, deployment)'),
    qvar("statefulset", "StatefulSet",
         'label_values(kube_statefulset_replicas{cluster=~"$cluster", namespace=~"$namespace"}, statefulset)'),
  ]},
  "panels": panels,
}
with open(f"{out}/dashboard.json", "w") as f:
    json.dump(dash, f, indent=2); f.write("\n")

# ConfigMap for the kube-prometheus-stack Grafana dashboard sidecar
body = json.dumps(dash, indent=2)
cm = ("apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: grafana-dashboard-workload-replicas\n"
      "  # Must be the namespace the Grafana sidecar watches (usually the kube-prometheus-stack namespace)\n"
      "  namespace: monitoring\n  labels:\n    grafana_dashboard: \"1\"\ndata:\n  workload-replicas.json: |\n"
      + "\n".join("    " + l for l in body.splitlines()) + "\n")
with open(f"{out}/configmap.yaml", "w") as f:
    f.write(cm)
