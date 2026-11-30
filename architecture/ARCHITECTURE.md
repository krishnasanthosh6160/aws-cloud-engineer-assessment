# Architecture rationale

## Request and network paths

Route 53 resolves the API name to an internet-facing ALB. TLS terminates with ACM, WAF applies managed rules and an IP rate limit, and the ALB routes to healthy IP targets on port 8000. Tasks have no public addresses. Their security group accepts traffic only from the ALB group. Database port 5432 accepts only the application/migration task security group; database subnets have no default internet route.

Public subnets route to an Internet Gateway. Application subnets route outbound HTTPS through a same-AZ NAT Gateway in production; an S3 gateway endpoint avoids NAT charges for S3/ECR layer traffic. Non-production intentionally uses one NAT and single-AZ RDS to reduce cost. ECR APIs, Secrets Manager and CloudWatch use NAT; interface endpoints are a later cost/security tradeoff. DNS uses the VPC resolver.

Public TLS and database TLS are implemented. ALB-to-task HTTP stays inside the VPC behind security-group restrictions; it is not end-to-end encryption. If policy requires every hop encrypted, add container TLS and an HTTPS target group, or a service mesh with certificate lifecycle management. Document that exception rather than claiming HTTP is encrypted.

## Compute and availability

Fargate suits a small stateless API with no host requirements. Minimum two tasks, AZ rebalancing, ALB health checks, rolling deployments (100% minimum/200% maximum), draining and a deployment circuit breaker reduce disruption. One worker/task makes the connection budget explicit. Keep spare capacity to serve peak demand after losing an AZ; merely placing two undersized tasks in two AZs is insufficient.

RDS Multi-AZ DB instance deployment provides a synchronous standby and managed failover in production. That standby is not a read-scaling replica. Database failover still causes transient application errors; the application responds with 503 and clients use bounded idempotent retries. Backups/PITR, restore drills and a separate regional recovery plan cover failures that HA does not.

## Connections and growth

Baseline app pool is 5/task with zero overflow. Ten normal tasks imply at most 50 app connections; a 200% rolling surge could imply 100, before Lambda, migration and monitoring connections. Measure the actual RDS `max_connections`, keep at least 20–30% headroom and cap Lambda concurrency during migration. Do not assume the instance class is sufficient until load-tested. The connection alarm at 80 is an intentionally early baseline warning, not a claim about the RDS limit.

RDS Proxy is a considered extension for mixed Lambda/ECS bursts, not included here. Evaluate session pinning, supported PostgreSQL settings, transaction behavior and cost before inserting it; the current per-session timeout connection options may require adapting for proxy compatibility. A proxy cannot remove query/lock bottlenecks or make unlimited writes safe.

Scale ECS based on CPU initially, then measured ALB requests per target or a suitable custom saturation metric. Measure memory, latency and DB pressure as guardrails. At high growth use cache/read replicas for eligible reads, CloudFront/private S3 for static objects, and SQS workers for side effects. No write response or tenant-sensitive read is cached without explicit semantics.

## Retained serverless components

S3 is retained for logs/assets; Secrets Manager and managed observability reduce operations. Lambda can remain for short, bursty S3/SQS events and scheduled maintenance. SQS isolates background work with retries and a DLQ. Those application workers/queues are design extensions because this API only commits and retrieves orders. Long-running CPU-heavy consumers would use ECS workers instead.

## Implemented versus proposed

Implemented: FastAPI, PostgreSQL persistence, idempotency, Compose, ECS/Fargate templates, ECR, private RDS, VPC routes/NAT, ALB/ACM/Route 53, WAF, Secrets Manager containers, restricted IAM, S3, CloudTrail, CloudWatch alarms and CI/CD.

Proposed only: existing Lambda/API Gateway integration, weighted migration DNS records, CDC from a different database, RDS Proxy, CloudFront distribution, ElastiCache, read replicas, SQS/Lambda business consumers, transactional outbox, JWT authorization, regional DR, tracing and synthetic-monitor infrastructure. The final target stack must be deployed under a new hostname during migration; it must not overwrite the live API DNS record prematurely.

## Sources

- [ECS availability guidance](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/capacity-availability-best-practice.html)
- [ECS load balancing](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/service-load-balancing.html)
- [RDS Proxy](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-proxy.html)
- [Terraform S3 backend locking](https://developer.hashicorp.com/terraform/language/backend/s3)
- [GitHub OIDC with AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
