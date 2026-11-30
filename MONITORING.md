# Observability and alerting

## Signals and ownership

CloudWatch collects ECS JSON request/database logs, container insights and AWS service metrics. ALB access logs go to S3; CloudTrail management events go to a separate prefix. Assign an on-call owner, escalation path and runbook to each production alarm. Confirm SNS subscriptions and test delivery before declaring monitoring complete.

Dashboards should show requests, successful orders, p50/p95/p99 latency, 4xx/5xx by backend/version, ECS desired/running/pending/healthy tasks, CPU/memory, RDS connections/CPU/free memory/storage/read-write latency, and Lambda invocations/duration/errors/throttles/concurrency during cutover. Compare error **ratios** against request volume, not only counts. Track API Gateway metrics while it remains in use.

The sample logs include request ID, route template, status and duration with no payload/credentials. Add tenant-safe correlation with existing upstream request IDs and distributed OpenTelemetry traces for database/downstream spans during production integration; tracing instrumentation is not included here. Add custom pool-wait, idempotency replay/conflict, order-created and outbox/DLQ metrics as those components are introduced.

## Implemented Terraform alarms

Unless specified, evaluate 60-second periods, breach 2 of 3 periods, and send to SNS. Thresholds are initial examples that require tuning after load testing.

| Alarm | Initial threshold | Why/action |
|---|---|---|
| ALB-generated 5xx | >5/min | Ingress/target-availability problem; inspect target health/listeners |
| Target-generated 5xx | >5/min | Application/DB errors; correlate sanitized app logs |
| Unhealthy targets | >0 | Lost redundancy or rollout failure; inspect reason codes/AZ distribution |
| RDS connections | >80 | Early warning against connection budget; inspect pools/Lambda surge |
| RDS CPU | >80% | Query/compute pressure; inspect waits/plans before resizing |
| RDS free storage | <5 GiB | Avoid storage exhaustion; investigate growth/autoscaling limits |
| ECS memory | >80% | OOM risk; check leaks/task sizing and restart history |
| ALB p95 response time | >500 ms for 3 periods | Latency regression; compare app/query/pool timings |

The connection threshold is not derived from a universal RDS limit. Tune from measured `max_connections` and reserve; rolling surges can exceed normal-state usage. Fixed error counts are a simple baseline; add CloudWatch metric math to page on ratios/burn rate with minimum traffic volume.

## Required operational extensions

- Synthetic authenticated create/get/replay checks from outside the VPC; keep synthetic orders distinguishable and reconcile them. `/ready` alone cannot verify write permission or business correctness.
- No-traffic/heartbeat and desired-versus-running alarms. Implemented alarms treat missing data as non-breaching to avoid bootstrap noise; therefore total traffic/metric loss needs an independent synthetic monitor.
- Lambda error/throttle/duration alarms and API Gateway latency/5xx while migrating; they cannot be created accurately without the existing resource identities.
- RDS failover/storage events, backup failures, restore drills, certificate expiry and audit/log-delivery checks.
- Future queue age/DLQ count, replica lag, cache evictions, NAT port allocation errors and business duplicate/missing-order signals.

## Investigation and retention

Use time-aligned dashboards segmented by backend and release, then trace request IDs through logs. Avoid high-cardinality customer/order IDs in metrics. CloudWatch app log retention is 30 days in prod and 7 elsewhere; S3 access/audit logs expire after 365 days, with noncurrent versions after 30 days. Validate regulatory requirements before changing retention. Restrict log readers and redact SQL/URL data. Perform monthly alarm drills and a post-release comparison to baseline; alert quality is demonstrated by a delivered, actionable page rather than a count of configured alarms.
