# Tutorial: deploy Dependency-Track

This tutorial takes you from an empty Kubernetes model to a working, observable
Dependency-Track instance.

## Prerequisites

- A Juju controller bootstrapped on a Kubernetes cloud (Juju 3.6+).
- Internet access from the cluster to pull charms and images.

## 1. Create a model

```bash
juju add-model dependency-track
```

## 2. Deploy PostgreSQL

Dependency-Track stores all of its state in PostgreSQL.

```bash
juju deploy postgresql-k8s --channel 14/stable --trust --storage pgdata=10G
```

> **Size the database storage.** The PostgreSQL charm defaults to a 1Gi
> `pgdata` volume. Dependency-Track's automatic schema migration and seeding
> (plus write-ahead log) fill that on first boot, leaving the unit
> `blocked: <10% free space on pgdata volume` and the API server stuck
> `waiting for the API server to become ready`. Always pass an explicit
> `--storage pgdata=<size>` (10G is a sensible starting point; grow it for
> large BOM datasets). The bundle in `bundle/bundle.yaml` sets this for you.

## 3. Deploy the Dependency-Track charms

```bash
juju deploy dependency-track-api-server --channel latest/stable
juju deploy dependency-track-frontend   --channel latest/stable
```

## 4. Relate the components

```bash
# The API server needs a database.
juju integrate dependency-track-api-server:database postgresql-k8s

# The frontend needs to know the API server's URL and OIDC settings.
juju integrate dependency-track-frontend dependency-track-api-server
```

At this point the API server will become `active` once the database is ready and
the initial schema migration has run (this happens automatically on first
start). The frontend will report that it is **waiting for the API server's
external URL** — that is expected, because the browser needs an ingress URL to
reach the API. Add ingress next.

## 5. Expose with ingress

```bash
juju deploy traefik-k8s --channel latest/stable --trust
juju integrate dependency-track-api-server:ingress traefik-k8s
juju integrate dependency-track-frontend:ingress   traefik-k8s
```

Once Traefik is active it gives each component an external URL, the API server
publishes its URL to the frontend, and the frontend becomes `active`.

Find the frontend's URL:

```bash
juju run traefik-k8s/0 show-proxied-endpoints
```

Open it in a browser. The default login is `admin` / `admin`; you will be forced
to change the password on first login.

> For production, put TLS in front of the ingress — see
> [Expose with ingress and TLS](how-to-ingress-tls.md). The frontend talks to
> the API server over whatever scheme the ingress advertises, so terminate TLS
> at the ingress for both components.

## 6. Add observability (optional but recommended)

If you have the [Canonical Observability Stack](https://charmhub.io/topics/canonical-observability-stack)
deployed (typically in another model, offered over cross-model relations):

```bash
juju integrate dependency-track-api-server:metrics-endpoint   <prometheus>
juju integrate dependency-track-api-server:grafana-dashboard  <grafana>
juju integrate dependency-track-api-server:logging            <loki>
```

You will get six Grafana dashboards (overview, database, cache, notifications,
runtime, and the analysis engine) and alert rules out of the box.

## Next steps

- [Configure single sign-on](how-to-configure-sso.md)
- [Scale the API server](how-to-scale.md)
- [Back up and restore](how-to-back-up-and-restore.md)
