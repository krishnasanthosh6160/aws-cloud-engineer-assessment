# Growth from 5,000 to 50,000+ concurrent users

Concurrent users are not requests per second. Measure request frequency, active/idle fraction, request duration, burst patterns, read/write mix and SQL work. For example, 50,000 active users making one request per 10 seconds imply roughly 5,000 RPS; one per second implies 50,000 RPS. Neither estimate sizes the platform without benchmarks.

## Capacity plan

1. Benchmark one task using realistic payloads, data cardinality, authentication and DB latency. Record sustainable RPS at agreed p95/p99 and error rate, CPU/memory and pool wait.
2. Estimate required tasks from measured safe RPS/task, then include AZ-failure and rolling-deployment headroom. Test bursts and sustained load, not only a short happy-path benchmark.
3. Compute worst-case connections: tasks × workers × pool size, including rolling surge, old Lambda, workers and administrative reserve. Verify RDS CPU/memory/query capacity; stop scaling compute if it worsens DB saturation.
4. Rehearse task loss, AZ loss, DB failover, slow queries and downstream timeouts at load. Record maximum proven capacity and bottlenecks; do not claim 50,000-user support from a diagram.

| Layer | Scaling action | Guardrail/tradeoff |
|---|---|---|
| Compute | Fargate desired count via target tracking; CPU baseline, later ALB request/custom saturation target | Keep min two, spare capacity, bounded max; memory-bound APIs need more than CPU scaling |
| ALB | Multiple AZs, sufficient subnet IP space; inspect quotas/LCUs and request distribution | Long-lived connections/slow clients affect load and cost |
| RDS writer | Index/query/transaction tuning, then instance/storage/IOPS sizing | Writes and lock contention cannot be solved by read replicas |
| Reads | RDS read replicas and read routing | Async lag; route read-after-write/order confirmation to writer |
| Cache | ElastiCache for catalog/config/read-heavy derived data | TTL/invalidation, tenant scoping, cache stampede control; not the durable order store |
| Static content | CloudFront + private S3 with OAC | Cache versioned static assets; never cache POST or authenticated order responses indiscriminately |
| Background work | SQS queue, DLQ and bounded consumers | At-least-once delivery requires idempotent effects; use transactional outbox |
| Workers | Lambda for short/bursty work; ECS for longer/heavier work | Cap consumer concurrency to protect DB/downstreams; visibility timeout exceeds work time |
| Network | Per-AZ NAT, S3 endpoint; evaluate interface endpoints | Monitor NAT ports/errors, subnet ENIs/IPs, transfer cost and AZ dependencies |
| Monitoring | Dashboards, logs, tracing and SLO/burn-rate alerts | Control high-cardinality labels and sampling/retention costs |

The current Terraform implements CPU autoscaling, ALB and the production HA baseline. It does not create cache/read replicas/CloudFront/SQS workers. A Multi-AZ DB **instance standby** is for failover, not read offload. If regional RTO/RPO requires it, design cross-Region backups/replication and test a DNS/data recovery plan; multi-AZ alone is not regional DR.

Retain Lambda where it still fits: scheduled maintenance and event-driven processing do not have to move with the synchronous API. Consider EC2 capacity/Savings Plans only after sustained usage justifies operational complexity. Load-test artifacts, achieved throughput and region/account quota approvals are required before raising the sample `max_tasks` guardrail.
