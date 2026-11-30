# Security design

## Access boundaries

An internet user cannot directly access the database: RDS is non-public, its subnets have no internet default route, and its security group accepts port 5432 only from the application/migration task group. Applications have no public IPs and accept port 8000 only from the ALB. There is no SSH ingress or public database port. Use an approved private administrative path, not temporary `0.0.0.0/0` rules.

The ALB exposes HTTPS with ACM and redirects HTTP to HTTPS. WAF applies common managed rules and an IP rate limit; tune false positives in staging. WAF is not authentication and shared NAT users can hit IP limits. Application endpoints require a constant-time API key comparison. The sample has one trusted tenant; production public use requires real identity, tenant ownership checks, per-user quotas and server-side pricing.

## Credentials and IAM

Terraform creates the application secret container without values; `seed_secret.py` initializes it using short-lived operator credentials. RDS generates/manages its independent master secret. No real password is in Terraform variables/state or repository files. Local Compose/CI credentials are deliberately public disposable development values and must never be reused in AWS.

Runtime execution role reads only the application secret and pulls the specific ECR repository/writes the specific log group. Runtime task role has no AWS API grants. Migration execution role additionally reads the RDS master secret, restricted to an approved one-off task. Application DB role has SELECT/INSERT on orders and no schema ownership/DDL. Master credentials never enter web tasks. The sample migration task is highly privileged and requires protected release approval; a dedicated non-master schema owner is a future hardening option.

GitHub assumes an exact-subject OIDC role; no stored AWS access keys. `iam:PassRole` is limited to named ECS roles and the ECS tasks service. APIs such as ECR authorization and ECS task-definition registration require broad resource scope; other grants are resource-limited. Account administrators must protect the OIDC provider and infrastructure role separately. Do not give the deployment role AdministratorAccess.

## Encryption and audit

RDS storage/backups and S3 objects are encrypted at rest using AWS-managed/default encryption. Secrets Manager encrypts secret values. CloudWatch logs have service-side encryption; use customer-managed KMS keys if independent key control is required. Database TLS uses `verify-full` and the RDS CA bundle; public HTTPS uses ACM. The ALB-to-task hop is private HTTP, an explicitly documented baseline limitation.

S3 public access is blocked, bucket policies deny non-TLS access, versioning is enabled and logs have bounded retention. Assets are private and not served to clients until a CloudFront OAC/presigned-access design is added. CloudTrail records multi-Region management events with integrity validation into the private log bucket. S3 object data events and WAF full request logs are not enabled in this baseline; add scoped data events/redacted WAF logging when audit requirements justify the cost.

Application logs exclude bodies, API keys, database exception strings and SQL parameters. They contain generated request IDs, route templates, status and duration. RDS slow statement logs and ALB URL/query strings can contain sensitive data; restrict access/retention and prohibit secrets/PII in URL parameters. WAF sampled requests are disabled. Do not paste production secrets or unredacted logs into assessment evidence.

## Containers and supply chain

Non-root UID, read-only app filesystem, dropped capabilities, minimal Debian image and no embedded credentials reduce runtime exposure. CI audits Python dependencies and scans images for fixable HIGH/CRITICAL findings. The gate does not mean no vulnerability exists: review unfixed issues, reachability and compensating controls. ECR scans on push, tags are immutable, and deployment resolves a digest. Keep prior digests for rollback. Use signed images/SBOMs, action/base-image digest pins and hash-locked transitive dependencies for stricter production assurance.

## Operational controls and remaining work

Use separate production accounts/state, branch protection, CODEOWNERS/reviewers and protected GitHub environments. Test backups/restores and secret rotation. Application secret rotation is not automated; use a dual-user/overlap procedure as described in DEPLOYMENT.md. Review WAF thresholds, IAM drift, CloudTrail delivery and alarm subscriptions regularly. Add VPC Flow Logs and network inspection if required; they are not claimed as deployed. Before internet-facing multi-tenant production, replace the demo API key model and trusted prices, add ownership/rate/size limits, and complete threat modeling.
