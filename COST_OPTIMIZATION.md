# Cost optimization without sacrificing reliability

First attribute spend using Cost Explorer/CUR, environment/application/owner tags and service/Region/usage-type breakdowns. Compare cost per successful order/request against demand, not only the monthly bill. Inspect changes around releases, data transfer, retries and unused resources. Establish AWS Budgets/anomaly notifications as account controls (not provisioned by this stack).

| Recommendation | Evidence/action | Reliability guardrail |
|---|---|---|
| Right-size compute | Compare sustained CPU/memory/latency with allocations; benchmark smaller tasks or Graviton-compatible images | Keep AZ-loss and burst headroom; architecture-specific images must be tested |
| Autoscale and schedule non-prod | Scale from measured load; stop idle development services on an agreed schedule | Production retains at least two tasks; avoid scale-in oscillation |
| Compare Fargate versus EC2 | Model steady utilization plus host patching/on-call cost | Do not trade away isolation/maintainability for a small unit-price reduction |
| Reduce NAT processing | Use S3 gateway endpoint (implemented); compare interface endpoint fixed charges with actual traffic | Production keeps per-AZ NAT; one NAT is a documented non-prod compromise |
| Tune/size RDS | Fix slow queries, indexes and transaction scope before increasing class/IOPS | Keep prod Multi-AZ/backups; test resize and failover; track burst credits on T classes |
| Use cache/CDN where useful | Offload safe repeated reads and versioned static assets | No caching of writes or cross-tenant sensitive results; account for invalidation cost |
| S3 lifecycle and incomplete uploads | Expire logs/noncurrent versions and abandon multipart uploads after reviewed retention | Preserve audit/legal requirements and required backup history |
| Bound logs/metrics | Explicit retention, reduced noisy logging, sensible trace sampling | Preserve incident evidence, audit trails and actionable alarms |
| Purchase commitments after measurement | Compute Savings Plans/RDS Reserved Instances for a stable baseline | Avoid committing peak/transient demand; keep flexible burst capacity |
| Remove unused resources | Find unattached EBS/EIPs, old LBs, idle databases, duplicate trails, orphaned snapshots and retired Lambda/API Gateway | Confirm owners, retention and rollback window before deletion |
| Reduce retry amplification | Bound retries and use durable idempotency | Reduces duplicate work while preserving safe retry outcomes |
| Spot for interruptible work | Use Fargate Spot/EC2 Spot for retryable background jobs | Do not place the entire availability-critical API baseline on Spot |

Keep ECR release images through the rollback window; the sample lifecycle only expires untagged layers after 14 days. Repeated protected tags need a separately reviewed retention policy. Storage autoscaling grows RDS storage but cannot simply shrink it later. NAT cross-AZ traffic and public IPv4/ALB/WAF fixed costs matter even at low request volume.

Do not quote a monthly saving without Region, traffic, storage, data transfer, availability requirements and observed utilization. Produce a before/after cost estimate and load/failure test for each change, then track realized cost per order and SLOs over a representative period.
