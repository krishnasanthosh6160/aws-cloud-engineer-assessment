# Runbook: HTTP 503 after deployment

## 1. Stabilize and classify

Freeze deployments and capture onset time, image digest, current/previous task revisions and any infrastructure/schema changes. Compare error rate with the pre-release baseline. Roll back promptly for a clear new-release regression with customer impact, preserving logs. A running ALB does not imply healthy targets.

Use access logs to compare `elb_status_code` and `target_status_code`. ALB-generated 503 with no target response suggests unavailable targets/routing; a target-generated 503 can be this application's database failure handler. Separate 502 (connection/protocol/response errors) and 504 (timeouts) rather than treating all 5xx alike. Correlate a request ID and time window; never infer origin only from the browser error page.

## 2. ALB and target groups

Verify DNS points to the intended ALB, HTTPS listener/certificate, listener rules, target group ARN, port 8000 and IP target type. Inspect `describe-target-health` reason codes, health transitions and target registration by AZ. Ensure `/health` returns 200 without auth and does not redirect to HTTPS internally. Check health intervals, grace periods, startup time and deregistration delay.

ALB can fail open when all registered targets are unhealthy, so an unhealthy-target state does not always mean traffic stops. Distinguish no registered targets from registered-but-unhealthy ones. Check ALB request/target connection errors and access logs alongside health state.

## 3. ECS service and containers

```bash
aws ecs describe-services --cluster "$ECS_CLUSTER" --services "$ECS_SERVICE"
aws ecs list-tasks --cluster "$ECS_CLUSTER" --service-name "$ECS_SERVICE"
# Use the ARNs above in describe-tasks; inspect stopped tasks separately.
aws elbv2 describe-target-health --target-group-arn "$TARGET_GROUP_ARN"
```

Inspect desired/running/pending counts, service events, rollout state, circuit-breaker actions, AZ distribution and deployment revision. A stable service may be a successful automatic rollback; verify the intended image/revision. For stopped tasks inspect exit code, OOMKilled, essential-container exit, image pull errors and secret initialization failures.

Verify image exists at the expected architecture/digest, app listens on `0.0.0.0:8000`, command/environment are correct and the task/container port matches the target group. Review CloudWatch startup and request/database logs. Use ECS Exec only if separately enabled and authorized; this baseline does not enable it.

## 4. Network, permissions and dependencies

Check ALB SG → app SG:8000 and app SG → DB SG:5432. Verify task ENIs/subnets, NACL return paths, DNS resolution, routing and NAT availability. Image pulls/secret fetch/log startup depend on outbound HTTPS or appropriate VPC endpoints. Validate execution-role ECR/log/secret permissions separately from application task permissions.

Confirm Secrets Manager version/JSON keys, injected user/password, database host/name, RDS CA bundle and TLS verification. Never disable certificate validation as a permanent fix. Check RDS availability/failover events, connection limits, CPU/memory/storage, query locks and timeouts. A successful TCP connection does not prove credentials, TLS or SQL permissions are correct.

## 5. Resource and deployment pressure

Inspect ECS CPU/memory and OOM/restart counts. Check pending-task capacity/quota/subnet-IP exhaustion. Confirm autoscaling max/min/cooldowns and account Fargate quotas. Load-test task resources before raising max count; doubling tasks can double DB pools, and rolling deployments can temporarily double them again.

Check 100% minimum healthy/200% maximum deployment capacity, 60-second grace, 30-second target deregistration and graceful application shutdown. Long requests need an explicit timeout/draining policy. Avoid a configuration that stops all old tasks before new tasks pass health checks.

## 6. Recovery and validation

For bad image/config, restore the previous known-good task revision and wait. For shared DB issues, reduce concurrency/retry pressure, resolve locks/resource constraints and verify readiness before resuming traffic. Do not blindly roll back incompatible schema or increase connection limits beyond memory capacity.

Verify healthy targets across both AZs, intended running revision, successful `/ready` and authenticated create/get/replay smoke checks, normal error/latency/connection metrics and correct order counts. Watch at least 30 minutes plus representative load before closing. Record root cause, rollback result, customer impact and preventive changes.

Prevention: CI contract/concurrency/Compose tests, migration gate, liveness separate from readiness, circuit breaker, pool budget, readiness smoke test and alarm delivery checks.
