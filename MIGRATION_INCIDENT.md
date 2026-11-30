# Incident: 75% Lambda / 25% ECS traffic

Symptoms: increased API latency/5xx, sharply increased RDS connections, and reported duplicate orders. Treat this as a potential data-integrity incident as well as an availability incident. Connection growth is evidence, not proof of the root cause.

## First actions, 0–5 minutes

1. Declare incident ownership, freeze migration/deployments and record the change timeline, versions, actual backend traffic and DNS weights. Preserve logs and request/idempotency IDs without exposing customer payloads.
2. Verify duplicates using order/business identifiers: distinguish repeated client requests from multiple committed orders or payment effects. If writes can corrupt data, disable the affected operation at ingress and communicate a temporary write outage.
3. Compare old/new latency and error rates. If user impact is sustained and the old path is proven healthy/capable, shift traffic toward it. DNS rollback takes time; cached clients may continue hitting ECS.
4. Check shared database capacity before adding compute or restoring unrestricted Lambda concurrency. Cap retries/concurrency if necessary. Do not restart every task and trigger a reconnection storm.

## Metrics and evidence

| Layer | Inspect | Question answered |
|---|---|---|
| API Gateway | Count, Latency, IntegrationLatency, 4XXError/5XXError and access/integration logs | Is the original path also degrading? |
| Lambda | Invocations, Duration p95/p99, Errors, Throttles, ConcurrentExecutions, logs | Concurrency/retries/connection reuse regression? |
| ALB | RequestCount, TargetResponseTime p95/p99, HTTPCode_ELB_5XX_Count versus HTTPCode_Target_5XX_Count, target health and access logs | Ingress-generated or application-generated errors? |
| ECS | Running/pending tasks, service events, stopped reasons, exit codes, CPU/memory, restarts | Undersized tasks, bad rollout or scale-out event? |
| Application | Request IDs, backend version, sanitized database errors, timings; add pool wait/replay metrics | Timeout before or after commit? Pool queueing? |
| RDS | DatabaseConnections, CPUUtilization, FreeableMemory, FreeStorageSpace, ReadLatency/WriteLatency, DiskQueueDepth | Connection, CPU, I/O or memory saturation? |
| PostgreSQL | `pg_stat_activity`, `pg_locks`, long/idle transactions, wait events, query plans | Leak, lock contention, slow query or retry storm? |
| Migration/CDC | Replication lag, failed records, checksum/business totals | Inconsistent state between databases? |

Use approved database access. Start with read-only diagnostics:

```sql
SELECT application_name, state, wait_event_type, wait_event, count(*)
FROM pg_stat_activity
GROUP BY 1,2,3,4 ORDER BY count(*) DESC;

SELECT pid, state, now()-xact_start AS transaction_age, wait_event_type, wait_event
FROM pg_stat_activity
WHERE xact_start IS NOT NULL
ORDER BY xact_start LIMIT 20;

SHOW max_connections;
```

Do not log/export unrestricted query text containing customer data. Cancel only positively identified harmful queries through the incident process; terminating all connections can increase impact.

## Root-cause hypotheses to test

- **Pool multiplication:** correlate task/worker changes with `tasks × workers × (pool+overflow)`, rolling surge and Lambda connections. If connections rose before latency, this is plausible; verify actual pool settings and active sessions.
- **Slow/locked transactions:** if query latency/wait events rose first, connections may be a consequence. Check new queries/indexes, transaction duration and locks. Fix query/transaction behavior, not merely the connection cap.
- **Retry amplification:** compare client retries, ALB/app errors and order commits. A request may commit, time out, and retry through the other backend. Missing shared idempotency explains duplicates.
- **Deployment incompatibility:** compare image/config/schema differences and response behavior. Authentication/validation mismatches can create asymmetric failures.

Use a timeline, targeted logs and controlled staging reproduction to choose among hypotheses. Confirm the fix by observing a reversal in both the cause metric and user symptoms. Do not diagnose only from coincident graphs.

## Pause, rollback or continue

Pause immediately. Roll back the traffic shift if 5xx >1% for 5 minutes, p95 breaches the agreed target/baseline by >20% for 5 minutes, connection headroom falls below 25%, or healthy capacity cannot handle demand. These are example gates to tune against baseline and sample size. Any verified duplicate committed order, missing write or inconsistent payment warrants an immediate correctness stop, regardless of thresholds.

For shared DB overload, traffic rollback alone can make things worse: reduce admission/concurrency, stop unbounded retries and restore capacity deliberately. Continue only after root cause is fixed, order reconciliation is complete, tests/load reproduction pass and at least 30–60 clean minutes at the previous safe step show restored headroom. Obtain incident-owner agreement and return to a smaller canary.

## Duplicate prevention and data consistency

Use the same database-enforced idempotency key/hash transaction in both paths before canary traffic. Never generate a new key for an automatic retry. Keep a single authoritative writer. For multi-tenant production, scope uniqueness to authenticated tenant plus key. Use an outbox plus idempotent consumers for payment/email/inventory; this sample API has no such external side effects.

Reconcile the incident window by request/key/order/business transaction and payment-provider reference. Preserve the audit trail; do not delete duplicate records blindly. Perform reviewed compensating actions/refunds where required, and verify read-after-write across both backends. Document customer impact, detection gaps, root cause, corrective actions, owners and deadlines in a post-incident review.
