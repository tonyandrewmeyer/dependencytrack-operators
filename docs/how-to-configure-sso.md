# Configure single sign-on (OIDC / LDAP)

Dependency-Track supports OpenID Connect and LDAP for authentication. Configure
either on the **API server** charm; for OIDC the relevant settings are
automatically propagated to the frontend over the `dependency-track` relation,
so the login button and flow are wired up for you.

## OpenID Connect

```bash
juju config dependency-track-api-server \
  oidc-enabled=true \
  oidc-issuer=https://idp.example.com/realms/main \
  oidc-client-id=dependency-track \
  oidc-username-claim=preferred_username \
  oidc-teams-claim=groups
```

Optional behaviour:

```bash
juju config dependency-track-api-server \
  oidc-user-provisioning=true \
  oidc-team-synchronization=true \
  oidc-teams-default="Viewers" \
  oidc-login-button-text="Login with SSO" \
  oidc-flow=code
```

- `oidc-issuer` must serve `/.well-known/openid-configuration`.
- The issuer must allow the frontend's external (ingress) origin as a redirect
  URI / web origin in your identity provider.
- `oidc-user-provisioning` auto-creates accounts on first login;
  `oidc-team-synchronization` maps the `oidc-teams-claim` to Dependency-Track
  teams. Map those teams to permissions in the Dependency-Track UI under
  *Administration → Access Management*.

## LDAP

```bash
juju config dependency-track-api-server \
  ldap-enabled=true \
  ldap-server-url=ldaps://ldap.example.com:636 \
  ldap-base-dn="dc=example,dc=com" \
  ldap-bind-username="cn=svc-dtrack,ou=svc,dc=example,dc=com" \
  ldap-username-format="%s@example.com" \
  ldap-user-provisioning=true \
  ldap-team-synchronization=true
```

The bind password is sensitive, so it is supplied as a **Juju user secret**
rather than a plain config value:

```bash
juju add-secret dtrack-ldap-bind password=<bind-password>
# -> secret:cvh...
juju grant-secret dtrack-ldap-bind dependency-track-api-server
juju config dependency-track-api-server ldap-bind-password=secret:cvh...
```

(Store the bind password under the key `password`.)

## Anything not exposed as an option

Less common LDAP attributes and filters (group filters, search filters, the mail
attribute, ...) can be set through the `extra-config` escape hatch using the
upstream property names, for example:

```bash
juju config dependency-track-api-server extra-config="
dt.ldap.groups.filter=(&(objectClass=group)(objectCategory=Group))
dt.ldap.security-auth=simple
"
```

See the [Dependency-Track configuration reference](https://docs.dependencytrack.org/)
for the full list of properties.
