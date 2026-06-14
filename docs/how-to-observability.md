# Integrate observability

The API server charm is a first-class citizen of the
[Canonical Observability Stack](https://charmhub.io/topics/canonical-observability-stack)
(COS): it exposes Prometheus metrics, ships Grafana dashboards and alert rules,
and forwards its logs to Loki.

## What you get

- **Metrics** — the API server exposes Prometheus metrics on its management port
  (9000) at `/metrics`. The charm advertises this scrape target over the
  `metrics-endpoint` relation. Metrics cover the JVM, the HikariCP database
  connection pools, the event/notification system, search indexes, and the
  analysis engine.
- **Dashboards** — six Grafana dashboards are provided over the
  `grafana-dashboard` relation: overview, database, cache, notifications,
  runtime, and the analysis engine.
- **Alerts** — rules for the API server being down, database-pool saturation,
  threads waiting for connections, and high JVM heap usage.
- **Logs** — all workload-container logs are forwarded to Loki over the
  `logging` relation.

> Metrics are enabled by default (`metrics-enabled=true`) and are only reachable
> in-cluster, on the management port. Set `metrics-enabled=false` to turn the
> endpoint off entirely.

## Relate to COS

COS usually runs in its own model and exposes its endpoints as
[cross-model offers](https://documentation.ubuntu.com/juju/en/latest/howto/manage-cross-model-integrations/).
With those offers consumed into your model as `prometheus`, `grafana`, and
`loki`:

```bash
juju integrate dependency-track-api-server:metrics-endpoint  prometheus
juju integrate dependency-track-api-server:grafana-dashboard grafana
juju integrate dependency-track-api-server:logging           loki
juju integrate dependency-track-frontend:logging             loki
```

The dashboards appear in Grafana automatically, wired to the Prometheus
datasource, and the alert rules are loaded into Prometheus/Alertmanager.

## Forwarding logs only

If you only want logs (no full COS), relate just the `logging` endpoints to a
Loki charm. The frontend forwards its nginx access/error logs too.
