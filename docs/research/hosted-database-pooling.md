# Hosted database client lifecycle

Checked 2026-11-30 against the primary SQLAlchemy documentation:

- [SQLAlchemy connection pooling](https://docs.sqlalchemy.org/en/20/core/pooling.html): `NullPool` opens/closes the underlying connection for each checkout/return and is compatible with async engines.
- [SQLAlchemy async engine documentation](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html): supports `poolclass=NullPool` with `create_async_engine`.

During live course/illustration verification, the API initially served Asha's eighteen lesson/language combinations, then image requests failed with connection-stack traces and the database health probe timed out. The original engine configuration retained a default pool in every instance. Connection pressure from concurrent requests and overlapping hosted instances is the suspected cause; the provider's exact connection-limit exception was not captured in the sampled log lines.

Production now uses `NullPool` to release idle clients to the hosted pooler. Local Compose retains its existing SQLAlchemy pooling. No credentials, TLS settings, schema, or provider plan changed. Course coverage verification is bounded and sequential; it is not a load test.
