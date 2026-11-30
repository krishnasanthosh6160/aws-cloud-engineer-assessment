# AWS Cloud Engineer Assessment — Order Management Platform

A runnable FastAPI order API and an AWS deployment design for migrating API Gateway/Lambda traffic to ALB/ECS Fargate. The central safety controls are durable idempotency, bounded database connections, backward-compatible schema changes, and staged traffic cutover.

**Status:** source solution, not an already deployed production environment. See [VALIDATION.md](VALIDATION.md) for executed checks and limitations. No AWS resources, GitHub repository, or email submission are created by this package.

## Architecture and decisions

![Production architecture](architecture/architecture-diagram.png)

Production uses one Region, two Availability Zones, public ALB/NAT subnets, private Fargate application subnets, and isolated RDS PostgreSQL database subnets. ACM terminates public HTTPS; WAF protects the ALB. ECS reaches RDS over certificate-verified TLS. Secrets Manager injects runtime credentials; application data and logs are encrypted at rest.

Fargate removes host administration while retaining container deployment and resource controls. EC2 is justified if specialized host features or measured sustained-load economics require it. A Lambda migration is not automatically an improvement: compare latency, database pressure, operating cost, and platform constraints first.

The implemented baseline uses **direct RDS connections with bounded pools**. RDS Proxy, SQS/Lambda workers, CloudFront, read replicas, ElastiCache, and distributed tracing are documented extensions, not resources silently claimed as implemented. See [ARCHITECTURE.md](architecture/ARCHITECTURE.md).

## Repository map

| Path | Contents |
|---|---|
| `app/` | FastAPI factory, validation, SQLAlchemy model, runtime configuration, migration bootstrap, tests |
| `migrations/` | Versioned Alembic schema migration |
| `compose.yaml`, `docker/` | Local PostgreSQL/API stack and non-root image |
| `terraform/` | Network module, RDS, ECS, ECR, ALB, HTTPS, WAF, IAM, S3, CloudTrail, alarms |
| `terraform/bootstrap/` | Independent protected state bucket bootstrap |
| `.github/workflows/` | Test/build/security checks and gated deployment |
| `scripts/` | Credential initialization, migration/deployment helper, smoke test, diagram generation |
| `MIGRATION.md` | Compatibility, data, routing, rollback and validation plan |
| `MIGRATION_INCIDENT.md` | 75/25 migration incident response |
| `INCIDENT_RESPONSE.md` | Deployment-related HTTP 503 runbook |
| `SECURITY.md`, `SCALABILITY.md` | Controls, tradeoffs and growth plan |
| `MONITORING.md`, `COST_OPTIMIZATION.md` | Alerts, investigation and cost controls |
| `DEPLOYMENT.md` | Ordered AWS bootstrap, CI variables and release procedure |

## Run locally

Prerequisites: Docker Engine/Desktop with Compose v2.20+, or Python 3.12 and PostgreSQL 16 for native execution. From the repository root:

```bash
docker compose up --build
```

`docker compose up` also works. Compose waits for PostgreSQL, runs Alembic once in a separate migration service, and starts the API. Open <http://localhost:8000/docs>. Database storage persists in a named volume and is not published to the host. The API is bound only to host loopback.

```bash
curl -s http://localhost:8000/health
curl -i http://localhost:8000/orders \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: local-development-api-key-change-me' \
  -H 'Idempotency-Key: example-order-0001' \
  -d '{"customer_id":"customer-1","currency":"USD","items":[{"sku":"BOOK","quantity":2,"unit_price_cents":1250}]}'
curl -s http://localhost:8000/orders/REPLACE_WITH_RETURNED_UUID \
  -H 'X-API-Key: local-development-api-key-change-me'
python scripts/smoke.py
```

Use `curl.exe` in Windows PowerShell or use Bash/WSL for the multiline examples. Set `API_KEY` in a local `.env` if desired; never use the development value in AWS. `docker compose down` preserves data. **`docker compose down -v` deletes the local database** and is only for disposable testing.

Alternative Compose entry: `docker compose -f docker/docker-compose.yml up --build`.

### Native development and tests

```bash
python -m venv .venv
source .venv/bin/activate  # PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@localhost:5432/orders'
export API_KEY='replace-with-a-local-key-at-least-24-characters'
alembic upgrade head
uvicorn app.main:create_app --factory --port 8000
# In another activated shell:
pytest -q
export TEST_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@localhost:5432/orders_test'
DATABASE_URL="$TEST_DATABASE_URL" alembic upgrade head
pytest -q -m postgres
ruff check .
pip-audit -r requirements.txt
```

The PostgreSQL concurrency test uses a disposable database already migrated to head. SQLite tests are fast API-contract checks; they do not prove PostgreSQL locking behavior. CI executes both.

## API contract

| Endpoint | Result |
|---|---|
| `POST /orders` | 201 with generated UUID, immutable items and computed integer total; requires `X-API-Key` and `Idempotency-Key` |
| `GET /orders/{id}` | 200, or 404 for missing order; requires API key |
| `GET /health` | Process liveness, no database dependency; container and ALB check |
| `GET /ready` | Database/schema probe; 503 if unavailable; deployment/synthetic checks |

Replays return the original order, 201 and `Idempotency-Replayed: true`. Reusing a key with a different payload returns 409. Invalid payloads return 422; missing/invalid credentials return 401. Database errors return sanitized 503 with `Retry-After`. Clients must retry with the **same key and same payload**, exponential backoff and jitter. A timeout can occur after commit.

Amounts are integer minor units, not floating point. This exercise accepts trusted caller-supplied prices and any three-letter currency code; a real checkout must use a server-side catalog and supported-currency policy. The single API key represents one trusted internal tenant. `customer_id` is data, not an authenticated identity. This is **not** a public multi-tenant authorization system. Add OIDC/JWT identity, order ownership checks, per-tenant key scope and rate limits before that use.

## Configuration and container design

`DATABASE_URL` supports local execution. AWS instead supplies `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, and `API_KEY`; `DB_SSLMODE` defaults to `verify-full` with the RDS CA bundle. `DB_POOL_SIZE` defaults to 5, overflow is zero, and one Uvicorn worker runs per task. PostgreSQL connect/pool/statement/lock timeouts are bounded. Do not put credentials in image layers, build arguments, Terraform variables or repository files.

The Python 3.12 slim Debian image has broad wheel support and fewer runtime packages than a full distribution. A wheel-building stage keeps build work separate; requirements are cached before application source is copied. The runtime runs as UID 10001, with read-only filesystem and dropped Linux capabilities in the application task. It fetches the RDS trust bundle over HTTPS at build time. Update base images regularly, scan the exact release image and promote by digest. Production hardening should pin base/action digests and lock all transitive Python dependencies with hashes; direct dependencies are pinned here.

## Infrastructure, deployment and CI/CD

Follow [DEPLOYMENT.md](DEPLOYMENT.md) in order. A real hosted zone/domain, AWS account permissions, Docker build environment and GitHub environment variables are required. Placeholder domain/zone values must be replaced. No `terraform apply` has been executed as part of authoring this solution.

Terraform uses separate S3 state keys (preferably separate AWS accounts) for dev/staging/prod, versioning, encryption and native S3 lockfiles. Bootstrap state is initially local and must be secured/migrated to an administrative backend. Never commit state. Review a saved plan with the correct environment and apply that exact plan. The deployment IAM role cannot run infrastructure changes.

CI: code push/PR → API and PostgreSQL tests → dependency audit → Terraform format/validate → Docker build → image scan → Compose smoke test. Deployment is manually dispatched from `main`, repeats CI, then enters a protected GitHub environment → assumes AWS via OIDC → builds/scans/pushes an immutable image → migrates → updates ECS → waits and probes readiness. Automatic deployment on every push is intentionally disabled. See the environment setup and rollback instructions in [DEPLOYMENT.md](DEPLOYMENT.md).

## Final engineering answers

### 1. First five actions before changing production

1. Inventory APIs, Lambda settings, authentication, event sources, database engine/schema, external dependencies, retry semantics and business-critical writes.
2. Measure traffic, latency distributions, errors, concurrency, connection usage, query performance and cost; agree availability/latency SLOs and recovery objectives.
3. Validate the reason for migrating with a representative container proof of concept and load test; compare the operational and financial tradeoffs.
4. Establish shared idempotency, compatibility tests, backups plus a tested restore, schema compatibility, data validation and a staged traffic/rollback design.
5. Review security, quotas, capacity, monitoring, staffing and stop conditions; rehearse deployment/failure/rollback in staging and obtain the organization's production change authorization.

### 2. Biggest technical risks

Duplicate or missing business operations from retries and dual writes; database connection exhaustion from combined Lambda/ECS load; hidden API Gateway authentication/transformation behavior; incompatible schema changes that invalidate rollback; deployment health/port errors; uneven DNS cutover; lost in-flight requests; insufficient capacity after an AZ failure; and scaling compute faster than the database. Mitigations are documented in the migration and incident runbooks.

### 3. Decision when latency and 5xx increase

Freeze the traffic step, determine whether errors originate in the new path or shared dependencies, and compare to the baseline. Roll back the traffic shift for sustained user impact or immediately for data-integrity risk. Preserve enough old-path capacity, cap retry/concurrency pressure and reconcile committed writes. Continue only after a proven fix, a repeated load test and an agreed clean observation window. Do not continue just because the rollout schedule says so; do not assume rollback repairs shared database overload or duplicate orders.

## Assumptions, limitations and submission

The source database is assumed to be PostgreSQL-compatible and reusable during compute cutover; otherwise a separate CDC/data cutover project is required. The order is the transaction boundary; no payment, inventory or external side-effect integration is implemented. No regional disaster recovery deployment is included. Production task/database sizes are starting points, not a claim of 50,000-user capacity. Lower-cost non-production settings are not HA equivalents. See the verification evidence and required pre-production checks in [VALIDATION.md](VALIDATION.md).

Before submission, run the CI checks in your GitHub account, review every design decision, configure/test AWS if your assessment requires live deployment, and record actual results. Initialize/push this folder to your chosen GitHub repository and send that link to the hiring team yourself. For a private repository, grant the hiring team's identities access. This package contains no real credentials.
