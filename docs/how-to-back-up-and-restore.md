# Back up and restore

Almost all Dependency-Track state lives in **PostgreSQL**: projects, components,
findings, policies, users, teams, and — in v5 — the encrypted secrets and the
analysis engine's workflow state. Backing up Dependency-Track therefore means
backing up PostgreSQL, plus two charm-managed pieces described below.

## What to back up

1. **The PostgreSQL database** — the source of truth.
2. **The encryption key (KEK)** — the API server charm generates an AES-256
   key-encryption-key and stores it in a Juju secret. It is required to decrypt
   the secrets stored in the database (integration credentials, etc.). Without
   it, a restored database keeps its data but cannot decrypt those secrets.
3. **Uploaded files** — if `file-storage` is `local`, uploaded BOMs and
   generated reports live on the `data` storage. If it is `s3`, they live in
   your object store (back that up with your usual object-storage tooling). Note
   that these files are a cache/working set; the authoritative analysis results
   are in the database.

## Back up PostgreSQL

The `postgresql-k8s` charm has first-class, S3-based backups. Configure it once:

```bash
juju deploy s3-integrator
juju config s3-integrator endpoint=<endpoint> bucket=<bucket> region=<region>
juju run s3-integrator/leader sync-s3-credentials access-key=<key> secret-key=<secret>
juju integrate postgresql-k8s s3-integrator
```

Then take a backup and list backups:

```bash
juju run postgresql-k8s/leader create-backup
juju run postgresql-k8s/leader list-backups
```

See the [postgresql-k8s backup how-to](https://charmhub.io/postgresql-k8s/docs)
for full details, including scheduled backups.

## Back up the encryption key

Record the KEK so you can restore secrets alongside the database. The charm
provides an action that reveals the key currently in use:

```bash
juju run dependency-track-api-server/leader get-kek
```

Store the `kek` value securely (a password manager or vault), separately from
the database backup. To restore it into a fresh deployment, add it as a Juju
user secret, grant it to the application, and point the `kek` config option at
it:

```bash
secret_id=$(juju add-secret dtrack-kek kek=<base64-kek> | tail -1)
juju grant-secret dtrack-kek dependency-track-api-server
juju config dependency-track-api-server kek="$secret_id"
```

A provided KEK always wins over the charm-generated one, so this is safe to set
before or after relating the database.

> The KEK must be identical to the one used when the secrets were written, or the
> API server will refuse to start. If you only ever restore the database into the
> *same* Juju application (whose Juju secret is intact), you do not need to do
> this — the charm still holds the key.

## Restore

1. Restore PostgreSQL from a backup
   (`juju run postgresql-k8s/leader restore backup-id=<id>`).
2. Ensure the API server has the matching KEK (the original Juju secret, or set
   via the `kek` config option as above).
3. The API server reconnects, sees the restored schema, and becomes `active`.

## Disaster recovery checklist

- [ ] PostgreSQL backups configured and tested (`restore` actually works).
- [ ] KEK exported and stored securely, separately from the database backup.
- [ ] If using `s3` file storage, the bucket is included in your backup policy.
