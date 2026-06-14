# Operations reference

Quick facts an operator needs day to day.

## Components, ports, and endpoints

| Component | Container port | Purpose |
|-----------|----------------|---------|
| API server | 8080 | REST API (under `/api`) and web context |
| API server | 9000 | Management: health (`/health`) and Prometheus metrics (`/metrics`) |
| Frontend | 8080 | nginx serving the single-page application |

Useful endpoints (reachable inside the API server container):

- `http://localhost:9000/health` — readiness; reports `UP` only when the database
  is reachable, migrations are `COMPLETED`, and the analysis engine is `RUNNING`.
- `http://localhost:8080/api/version` — version JSON (the charm uses this to set
  the workload version shown in `juju status`).
- `http://localhost:9000/metrics` — Prometheus metrics (when `metrics-enabled`).

## Where state lives

| State | Location |
|-------|----------|
| Projects, components, findings, users, teams, encrypted secrets, engine state | PostgreSQL |
| Encryption key (KEK) | a Juju application secret managed by the API server charm leader |
| Uploaded BOMs / generated files | the `data` storage (`file-storage=local`) or object storage (`file-storage=s3`) |
| Rendered logback config | `/data/logback.xml` (so `log-level` takes effect) |

## The encryption key (KEK)

Dependency-Track v5 encrypts secrets it stores in the database with an AES-256
key-encryption-key. The charm generates it once on the leader, stores it in a
Juju secret, and injects it (`DT_SECRET_MANAGEMENT_DATABASE_KEK`) into every
unit so all units — and any restored database — can decrypt those secrets. Back
it up (see [Back up and restore](how-to-back-up-and-restore.md)); losing it means
losing access to the stored integration credentials.

## Status messages

| Status | Meaning |
|--------|---------|
| `blocked: Integrate with PostgreSQL ...` | No database relation. Relate to `postgresql-k8s`. |
| `waiting: waiting for database credentials` | Database relation present; PostgreSQL not ready yet. |
| `waiting: waiting for the leader to initialise the encryption key` | Non-leader unit waiting for the leader to create the KEK. |
| `blocked: file-storage=s3: integrate ...` | `file-storage=s3` without an `s3` relation. |
| `maintenance: waiting for the API server to become ready` (stuck) | Often the database is wedged. Check `postgresql-k8s`: `blocked: <10% free space on pgdata volume` means the `pgdata` volume is too small — redeploy PostgreSQL with `--storage pgdata=10G` (the default 1Gi cannot hold the migrated/seeded schema). |
| `active` | Serving. |
| Frontend `waiting: waiting for the API server's external URL` | The API server has no ingress yet, so there is no browser-reachable URL to give the SPA. |

## Configuration mechanism

The charm maps its configuration to Dependency-Track environment variables
(property `dt.foo.bar` → `DT_FOO_BAR`). Curated options cover common cases; the
`extra-config` option accepts any other property as `dt.key=value` lines and
overrides the curated options. The full property reference is in the
[upstream documentation](https://docs.dependencytrack.org/) and the annotated
`application.properties` in the upstream source.

## Default credentials

The initial administrator is `admin` / `admin`; Dependency-Track forces a
password change on first login. Configure SSO to avoid local accounts — see
[Configure single sign-on](how-to-configure-sso.md).
