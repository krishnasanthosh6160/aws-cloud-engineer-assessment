# Validation evidence and completion boundaries

Prepared 30 November 2026. This document distinguishes local verification from checks that require Docker, PostgreSQL, GitHub or AWS. No deployment result is invented.

## Executed locally

| Check | Result |
|---|---|
| FastAPI/API contract and deployment-helper tests | 16 passed; 1 PostgreSQL integration test skipped because no PostgreSQL server is installed |
| Tested API cases | Create/get, durable replay response, conflicting key, invalid payload, missing key/auth, missing/invalid ID, sanitized DB failure and independent liveness |
| Tested release cases | Successful deployment, failed migration does not update service, automatic rollout failure detected, failed smoke triggers rollback, task-definition read-only fields removed |
| Alembic migration test | Initial migration, repeated upgrade-to-head, persisted revision and unique idempotency constraint verified using SQLite |
| Ruff | Passed |
| Python AST / YAML parsing | Passed; YAML syntax check is not a GitHub execution or Compose semantic check |
| Terraform formatting and validation | Passed for main and state-bootstrap configurations, Terraform 1.15.7 / AWS provider 6.74.0 |
| Terraform mock-provider tests | 2 passed: production private/encrypted/Multi-AZ database, deletion protection, minimum task count, private task IPs, IP targets/health path; bootstrap zero tasks/no autoscaling |
| Architecture PNG | Generated and visually inspected; editable Mermaid and render source included |
| Documentation links | Checked against files in this package |

The local test environment emits a Starlette warning about future replacement of its httpx test transport. Tests pass with the installed versions. This is not a production request error.

## Security dependency evidence

The 21 resolved runtime dependency versions passed `pip-audit` with no known vulnerabilities, using the exact resolved version list, an explicit writable cache and a bounded request timeout. They were also queried against PyPI's version-specific vulnerability metadata with no advisories returned. See [runtime-dependencies.txt](validation/runtime-dependencies.txt) and [dependency-audit.json](validation/dependency-audit.json). These are point-in-time checks, not guarantees against unknown vulnerabilities. CI audits dependencies again and scans the actual image with Trivy. Container/OS-layer scanning has not run locally because Docker is unavailable.

## Not executed here

- Docker image build, Compose startup, Docker health checks and container security scan: no Docker CLI/engine is installed on this machine. CI includes them.
- PostgreSQL-specific concurrent uniqueness test: no local PostgreSQL server. CI migrates PostgreSQL 16 and submits 16 simultaneous/repeated requests, asserting one order.
- GitHub Actions workflow execution and GitHub repository publishing: this package has not been pushed to a selected repository/account.
- AWS authenticated plan/apply, DNS/certificate validation, secret initialization, RDS TLS/role grants, live ECS rollout, alarm delivery, failover, backup restore and traffic/load tests: no AWS deployment was performed.
- Actual Lambda integration, live traffic shift and database CDC: the existing system was not supplied. The runbooks explicitly identify integration prerequisites.

Terraform validation and mock plans prove configuration/schema invariants, not regional availability, quota sufficiency or live service behavior. API SQLite tests do not establish PostgreSQL concurrency correctness; the separate integration test is required.

## Submission readiness checklist

1. Replace sample domain/hosted-zone/environment values and review task/DB sizing.
2. Push to the chosen GitHub repository and obtain a fully passing Validate workflow, including PostgreSQL and Docker checks.
3. Configure exact OIDC trust and protected environment variables/reviewers; confirm the required workflow actions are allowed by organization policy.
4. If a live demonstration is required, follow DEPLOYMENT.md, verify staging create/get/replay with a restricted DB user and preserve actual deployment/test evidence.
5. Test alarm delivery, restore, rollback and representative peak/failure load before any production migration.
6. Implement existing authentication/API compatibility and shared Lambda idempotency before moving real traffic. Replace demo trust/pricing behavior for public multi-tenant use.
7. Review every decision/code path so the solution can be explained and modified during the interview. Share the repository link and private access with the hiring team.
