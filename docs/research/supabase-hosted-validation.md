# Supabase hosted validation

Verified 29 November 2026 against the newly provisioned, isolated Supabase Free resource `bologuru-validation`.

- Server reports PostgreSQL 17.12; available pgvector version is 0.8.2.
- The supplied `POSTGRES_URL` and `POSTGRES_PRISMA_URL` use transaction pooling on port 6543; the supplied non-pooling URL uses port 5432. The app uses asyncpg, so Prisma-specific parameters must not be copied into its SQLAlchemy URL.
- A read-only connection to the supplied pooler host on port 5432 succeeded with the provider credentials, a trusted Supabase CA, and hostname verification enabled. The public schema was empty before migration testing.
- Native `rediss://` access to the separate Upstash Free resource passed `PING` with TLS enabled. No OpenAI call was made.

## TLS trust material

The first connection using system roots failed certificate verification. Supabase's [SSL documentation](https://supabase.com/docs/guides/platform/ssl-enforcement) recommends `verify-full` with its CA certificate. The public certificate was downloaded over HTTPS from [Supabase's certificate download host](https://supabase-downloads.s3-ap-southeast-1.amazonaws.com/prod/ssl/prod-ca-2021.crt) and saved as `config/supabase-ca.crt`. It verified the actual pooler certificate and hostname successfully.

Certificate subject/issuer: `C=US, ST=Delware, L=New Castle, O=Supabase Inc, CN=Supabase Root 2021 CA` (the spelling is in the certificate).

DER certificate SHA-256 fingerprint: `80:70:25:AD:50:D4:ED:21:9D:2C:9C:7D:29:9C:00:4F:82:4E:B0:0C:F7:F6:5A:FE:F6:07:D0:7B:72:E6:CA:FA`.

This is public trust material, not a credential. The remote image sets `PGSSLROOTCERT` to its baked-in certificate path; hosted SQLAlchemy URLs use `ssl=verify-full`. No certificate or hostname verification is disabled.

The [asyncpg API reference](https://magicstack.github.io/asyncpg/current/api/index.html#asyncpg.connection.connect) documents `verify-full`, TLS contexts and connection parameters. The installed pinned asyncpg 0.32.0 implementation reads `PGSSLROOTCERT` when constructing its TLS context. [Supabase connection guidance](https://supabase.com/docs/guides/database/connecting-to-postgres) distinguishes session pooling (5432) from transaction pooling (6543); the latter requires separate prepared-statement compatibility work.

Migration, idempotent content refresh and final hosted health results are recorded in the [feasibility report](../metrics/free-tier-feasibility.md). Successful basic connectivity is not evidence that the public beta or live voice is ready.
