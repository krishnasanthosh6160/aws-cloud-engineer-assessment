# Serverless-to-container migration plan

## Objective and gates

Move API Gateway → Lambda → database to ALB → ECS Fargate → RDS with minimal downtime and no lost/duplicate logical orders. Zero downtime is an objective, not a guarantee: it depends on the existing data store, hostname, API semantics and compatibility. Migration orchestration against an existing environment is a runbook, not part of the fresh-stack Terraform.

Before production, agree baseline p95/p99 latency, 5xx ratio, throughput, order correctness, RPO/RTO and on-call ownership. Example initial acceptance targets: p95 <500 ms and no more than 20% above baseline; 5xx <1%; no confirmed duplicate/lost committed orders; at least 25% connection headroom. Calibrate these to the real workload rather than treating them as universal SLOs.

## 1. Assess the current platform

Inventory Lambda runtimes/versions, memory/concurrency, API Gateway transformations, authorizers, API keys/quotas, CORS, payload limits, timeouts, tracing, request IDs, event sources, VPC access and downstream retries. Determine database engine, schema, transaction isolation, indexes, constraints, backup/restore behavior and connection limits. Map each side effect: orders, inventory, payment, email and messages. Identify whether requests are sync or async and which clients can safely retry.

Capture normal/peak/burst traffic and Lambda duration/errors/throttles, API Gateway latency/integration latency/5xx, database query/lock/connection metrics and costs. Check DNS ownership and whether clients call a custom hostname or the AWS-generated execute-api endpoint. Establish baseline dashboards segmented by old/new backend.

## 2. Build and prove the target

Deploy the Terraform stack to a **new hostname** (for example `orders-target.example.com`) with no live traffic. Deploy the image and schema, then enable autoscaling. Validate TLS, WAF, health checks, private network paths, secrets, logs, database backups, task/AZ failure and rollback. Load test realistic read/write ratios and database cardinality. Verify request/response compatibility and ensure the API Gateway authentication/validation behavior is reproduced before routing real users to ALB.

Refactor Lambda handlers into ordinary FastAPI functions, initialize reusable clients at process scope, externalize configuration and local state, handle SIGTERM/draining, and remove assumptions about Lambda event shape or its execution context. Preserve API contracts and use strict timeout/retry budgets. The provided single-tenant API-key demo is not a drop-in replacement for an existing JWT authorizer; implement matching identity/ownership controls when needed.

## 3. Data strategy

**Preferred: keep the existing PostgreSQL writer.** Both paths use one authoritative database, compatible schema and the same durable idempotency mechanism. Apply expand-only schema changes first; backfill in bounded batches; verify old and new code against the expanded schema. Do not change compute and database engines in one uncontrolled cutover.

The sample `orders` table is a new application schema, not an automatic importer for an unknown existing schema. Add and test explicit mapping/backfill migrations for real records, including legacy order IDs and idempotency references.

**If the database must move:** assess DMS/native logical replication support, type/schema compatibility, replica identity, sequences, large objects and DDL limitations. Take a snapshot, bulk copy, then CDC while the old writer remains authoritative. Compare row counts and keyed checksums plus business totals; monitor lag and failed records. At final cutover stop/drain writes (or queue them), wait for zero acceptable lag, reconcile, reset sequences as required and switch both paths to the new writer. Resume writes only after validation. State the write-pause duration from a rehearsal.

Do not allow two independent active writers without a proven conflict-resolution design. After new-database writes begin, switching back to the old database can lose data unless reverse replication/reconciliation is ready. Application rollback and database rollback are separate decisions.

## 4. Consistency and duplicate requests

Deploy shared idempotency to Lambda **before** splitting traffic. The client supplies one stable key per logical order, reused for every retry. For the single-tenant sample, a database unique constraint enforces one row per key. Request hash mismatch returns 409. The order and idempotency record are one transaction/row, so concurrent inserts serialize on the unique index. A timeout after commit returns the stored order on retry. Keep keys for the documented retry/business lifetime; this sample retains them as long as the order.

Do not shadow production write requests to the second backend: that can create duplicate side effects. Shadow only sanitized read-only requests or sandboxed writes. For real external side effects, add an outbox record in the same transaction, publish asynchronously, and make each consumer/payment operation idempotent. SQS delivery is not a substitute for consumer deduplication.

## 5. Routing and DNS

If clients already use a custom hostname, provision that hostname's certificate/domain mapping on both API Gateway and ALB. Establish two weighted records with the same record name/type and distinct set identifiers, initially old=100/new=0. Manage these records in a separate reviewed migration configuration; the provided target stack's simple alias is not the migration router. Lower configurable DNS TTL sufficiently in advance; alias TTL behavior depends on the AWS target. Verify both endpoints directly with the right Host/SNI before changing live DNS.

Route 53 weights apply to DNS answers, not exact requests. Recursive resolvers, persistent connections and caches make 75/25 approximate and rollback non-instant. Observe actual traffic at each backend. Zero-weight records also have health-routing edge cases, so verify failover behavior; do not assume a zero weight is an unconditional deny. Never use DNS rollback as a sub-second safety mechanism.

If clients use the generated API Gateway hostname, DNS cannot transparently redirect that AWS-owned name. Retain API Gateway and introduce a supported private/public backend integration or migrate clients to a custom domain first. For precise per-request canary control, use a stable, tested L7 routing layer and preserve authorizer behavior; this is an explicit extra implementation, not an ALB target group pointed at an arbitrary API Gateway hostname.

## 6. Progressive cutover

| Step | New-path weight | Minimum observation and evidence |
|---|---:|---|
| Internal/staging | 0% public | Compatibility, load, restore and rollback rehearsals |
| Canary | 1%, then 5% | 30 min each plus enough write samples; inspect errors and reconciliation |
| Mixed | 25% | At least 60 min including representative load; check total DB connections |
| Expansion | 50%, then 75% | At least 60 min each; verify AZ headroom and pool saturation |
| Full | 100% | At least 24–48 h including a peak cycle before retirement |

These are minimum suggested windows, not a deadline to advance. Low-traffic workloads need longer for useful samples. At each gate check latency/error rates by backend, successful orders, idempotency conflicts/replays, database CPU/connections/locks/replication lag, ECS resource/health metrics and Lambda throttles. Exercise read-after-write through both paths. Keep old capacity and shared-schema compatibility until the rollback window closes.

## 7. Stop and rollback

Immediately freeze on any correctness concern, rising DB saturation, unhealthy target loss or SLO regression. For sustained new-path errors move weight toward the old backend; allow for DNS propagation and in-flight connections. Keep serving already-committed orders consistently. Bound Lambda concurrency and retries so rollback does not worsen database overload. Disable the faulty write path at a stable ingress layer if required for correctness, accepting a controlled write outage over corrupted orders.

Rollback to a previously verified Lambda version and compatible schema. Do not drop new columns/tables or replay every failed-looking request blindly. Inventory affected request IDs and idempotency keys and reconcile orders/payment outcomes. If the shared database remains unhealthy, treat it as a shared incident rather than repeatedly shifting traffic.

## 8. Post-migration validation and retirement

Reconcile counts, monetary totals and sampled orders by time window/customer/key; verify no missing committed writes or duplicate business effects. Check auth/CORS/errors, peak latency, backup/restore, logging, alert delivery, cost and rollback evidence. Keep old routes/deployment artifacts through the agreed rollback window, then remove unused Lambda/API Gateway capacity, obsolete IAM permissions and migration-only records. Retain suitable serverless event handlers. Update dashboards/runbooks and document results and remaining risks.

References: [Route 53 weighted routing](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/routing-policy-weighted.html), [weighted DNS caching](https://www.repost.aws/knowledge-center/route-53-fix-dns-weighted-routing-issue).
