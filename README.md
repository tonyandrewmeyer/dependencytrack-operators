# Dependency-Track operators

[Dependency-Track](https://dependencytrack.org) is an intelligent
[Software Composition Analysis](https://owasp.org/www-community/Component_Analysis)
(SCA) platform from the OWASP Foundation. It lets organisations identify and reduce
risk in the software supply chain by continuously analysing the open-source and
third-party components their applications depend on, using
[CycloneDX](https://cyclonedx.org) Software Bills of Materials (SBOMs).

This repository contains a set of [Juju](https://juju.is) charms that deploy and
operate Dependency-Track **v5** on Kubernetes, following the
[Juju](https://documentation.ubuntu.com/juju/) and
[Charm SDK](https://documentation.ubuntu.com/ops/) best practices.

## Architecture

Dependency-Track is composed of two independently scalable services. Rather than
bundling them into a single charm, each is operated by its own charm so that they
can be scaled, upgraded, and related independently — the idiomatic Juju approach.

```
                 ┌──────────────────────────┐
   browser  ───▶ │  ingress (traefik/nginx) │
                 └────────────┬─────────────┘
                    /         │        /api
            ┌───────▼──────┐  │  ┌──────▼─────────────────────┐
            │   frontend   │  │  │        api-server          │
            │  (nginx SPA) │──┘  │  (Java/Jetty REST + engine)│
            └──────────────┘     └──────┬───────────┬─────────┘
                                        │           │
                                ┌───────▼───┐  ┌────▼──────────┐
                                │ PostgreSQL│  │ object storage│
                                │  (charm)  │  │  (S3, opt.)   │
                                └───────────┘  └───────────────┘
```

| Charm | Directory | Workload |
|-------|-----------|----------|
| [`dependency-track-api-server`](./charms/dependency-track-api-server) | `charms/dependency-track-api-server` | The Dependency-Track API server: REST API, web context, and the embedded analysis engine. Requires PostgreSQL. |
| [`dependency-track-frontend`](./charms/dependency-track-frontend) | `charms/dependency-track-frontend` | The Dependency-Track single-page web UI (static assets served by nginx). |

Supporting artifacts:

| Path | Purpose |
|------|---------|
| [`rocks/`](./rocks) | [Rockcraft](https://documentation.ubuntu.com/rockcraft/) definitions for the OCI images the charms run. |
| [`terraform/`](./terraform) | A Terraform module that deploys the whole product (both charms + PostgreSQL + ingress + observability). |
| [`docs/`](./docs) | How-to guides covering day-2 operations: backup/restore, upgrades, scaling, TLS, and SSO. |

## Quick start

```bash
juju add-model dependency-track
juju deploy ./terraform   # or follow charms/dependency-track-api-server/README.md
```

See each charm's `README.md` and the [docs](./docs) for full deployment and
operational instructions.

## Versioning

These charms target **Dependency-Track v5** (the GA successor to the v4 series,
formerly developed under the codename *Hyades*). The OCI image tags the charms
deploy are pinned to a specific upstream release for reproducibility; see each
charm's `charmcraft.yaml`.

## License

The charms are licensed under the [Apache License 2.0](./LICENSE). Dependency-Track
itself is © the OWASP Foundation, also under Apache 2.0.
