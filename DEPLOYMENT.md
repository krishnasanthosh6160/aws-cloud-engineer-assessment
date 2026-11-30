# Deployment and operations

## Prerequisites and state

Use Bash/WSL/Linux for these commands and credential seeding; AWS CLI v2, Terraform >=1.10, Docker, Python 3.12, authenticated AWS SSO/short-lived role credentials, and a delegated public Route 53 zone are required. Account setup is not inferred from local credentials. Commands create billable resources when explicitly run.

```bash
aws sts get-caller-identity
terraform -chdir=terraform/bootstrap init
terraform -chdir=terraform/bootstrap plan -var='state_bucket_name=YOUR-UNIQUE-STATE-BUCKET' -out=bootstrap.tfplan
terraform -chdir=terraform/bootstrap apply bootstrap.tfplan
cp terraform/backend.hcl.example terraform/backend.hcl
# Edit bucket, region and environment-specific key in backend.hcl.
terraform -chdir=terraform init -backend-config=backend.hcl
```

Bootstrap uses local state initially: retain it securely, then migrate it into a separate administrative state key if desired. Never lose the bootstrap state or place it in Git. The backend role needs bucket listing, state GetObject/PutObject and lockfile GetObject/PutObject/DeleteObject. Enable account-level access logging/audit for administrative access. S3 versioning supports recovery, not concurrent edits without locks. Never force-unlock without confirming no active writer.

Use independent accounts for prod versus non-prod and different backend keys for every environment. Avoid sharing workspaces as the only isolation mechanism. Copy/edit the relevant tfvars with your domain and zone; sample identifiers are not deployable values. Validate available database versions/classes in the chosen Region.

## First infrastructure apply

Keep `enable_service = false` so no uninitialized image/secret/schema is served.

```bash
terraform -chdir=terraform plan -var-file=environments/staging.tfvars -out=release.tfplan
terraform -chdir=terraform apply release.tfplan
terraform -chdir=terraform output -json > deployment-output.json
python scripts/seed_secret.py "$(terraform -chdir=terraform output -raw application_secret_arn)"
```

The credential script refuses to overwrite an existing secret. It generates random application database and API credentials, and submits them on stdin without printing or writing them to disk. It uses `/dev/stdin`, so run it on Linux/WSL. RDS manages the independent master password. Terraform never reads either secret value into state.

Verify certificate validation, security-group paths, private subnet egress, S3 log delivery and email alert confirmation. An unconfirmed SNS email subscription delivers nothing. The initial ALB returns 503 until the first successful deployment, so use a **new staging/target hostname**, not the live production hostname.

## First image and service deployment

Set the following from Terraform outputs (or use them as GitHub environment variables):

| Variable | Terraform output/value |
|---|---|
| `AWS_REGION` | Chosen region |
| `ECR_REPOSITORY_URL` | `repository_url` |
| `ECS_CLUSTER`, `ECS_SERVICE` | `cluster`, `service` |
| `APP_TASK_FAMILY` | `app_task_family` |
| `MIGRATION_TASK_FAMILY` | `migration_task_family` |
| `APP_SUBNETS` | `app_subnets`, joined with commas, no spaces |
| `APP_SECURITY_GROUP` | `app_security_group` |
| `API_URL` | `api_url` |
| `AWS_DEPLOY_ROLE_ARN` | `github_role_arn` (GitHub only) |

Example for an authenticated operator, after exporting the variables:

```bash
REGISTRY="${ECR_REPOSITORY_URL%%/*}"
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$REGISTRY"
TAG="initial-$(date +%s)"
docker build --platform linux/amd64 -f docker/Dockerfile -t "$ECR_REPOSITORY_URL:$TAG" .
# Scan this image before pushing/deploying, as the provided workflow does.
docker push "$ECR_REPOSITORY_URL:$TAG"
DIGEST=$(aws ecr describe-images --repository-name "${ECR_REPOSITORY_URL#*/}" --image-ids imageTag="$TAG" --query 'imageDetails[0].imageDigest' --output text)
export IMAGE_URI="$ECR_REPOSITORY_URL@$DIGEST"
python scripts/deploy.py
```

The script registers image-specific app and migration revisions, runs a one-off migration task in private subnets, checks its exit code, updates the service, checks the actual deployed revision (a stable waiter alone can hide automatic rollback), and probes `/ready`. The migration task alone receives the master credentials. Runtime receives a role with SELECT/INSERT on orders, not DDL privileges. Migrations serialize through a PostgreSQL advisory lock and abort if another migration is active.

After first successful release, set `enable_service = true`, review and apply a new plan to enable autoscaling. The deployment script initially starts at least two tasks. Terraform intentionally ignores live service task-definition and desired-count drift because the release workflow/autoscaling own those fields. Terraform task definitions are the release **templates**: deploy after changing template environment, secret, CPU or memory settings. Merely applying Terraform does not roll those changes into the ignored service revision.

Retrieve the API key through an authorized secret reader and run `scripts/smoke.py` with `API_URL` and `API_KEY` set in a private terminal. The smoke test writes a real test order; use staging or an agreed synthetic customer. Record the test order for reconciliation.

## GitHub setup

Create `staging` and `production` GitHub environments with required reviewers and main-branch-only deployment rules. Populate the variables in the table. The Terraform production environment name is `prod`; the workflow environment is `production`. Configure one deployment role per account/environment.

Use an existing account OIDC provider for `https://token.actions.githubusercontent.com`, audience `sts.amazonaws.com`. Set `github_oidc_provider_arn` and `github_oidc_subject` in your reviewed Terraform configuration. Determine the exact GitHub `sub` claim for your repository/environment; newer repositories can use immutable owner/repository IDs. Do not blindly copy a name-based example or wildcard trust policy. Never print the raw bearer token. Apply the role and use its output ARN as `AWS_DEPLOY_ROLE_ARN`.

Dispatch Deploy on `main`, select staging, inspect results, then dispatch production for the same reviewed commit. The workflow currently rebuilds each environment's image; it scans each exact image before pushing. A stronger artifact-promotion workflow should build once, sign, and promote the same digest across accounts. GitHub Action tags are readable release pins; replace with reviewed full commit SHAs for stronger supply-chain guarantees.

The deployment role can register task definitions, pass the specific execution roles and launch migration tasks. It is therefore privileged enough to execute approved migration code with database administrator access. Protect the environment and workflow files accordingly; a stricter organization can split schema migration into a separate approver role. It has no Terraform infrastructure mutation rights.

## Rollback and rotation

ECS circuit breaker restores the last completed deployment when startup fails. The deployment helper additionally restores the previous revision/count if its rollout or readiness check fails. On a first deployment, that means returning to zero tasks, not pretending there is a healthy prior version. CI serializes deployments; operators must not run competing releases manually.

For a later application regression, identify the last known-good task definition from release output and update the ECS service to it; wait and verify application metrics and business writes. Maintain additive schema compatibility with both versions. Never automatically downgrade/drop production tables. If a migration fails, the service remains unchanged; inspect logs and the Alembic revision before retrying. A migration waiter timeout requires checking whether the task is still running before restarting it.

Credential values are injected at task launch, so updating a secret does not update running containers. The initial seed script is not a rotation system. For runtime DB rotation use dual users/overlapping credentials, grant the replacement, deploy/recycle all tasks, verify, then revoke the old credentials. Do not simply change the current password while old tasks still reconnect with it. API key rotation likewise needs overlap support in the application before zero-downtime rotation is promised. RDS master rotation is managed separately by RDS.

## Infrastructure changes and cleanup

Run format/validate, produce an environment-specific plan using an infrastructure role, review replacements and costs, and apply the exact saved plan in an approved window. Test RDS upgrades and restores in staging. Protect state access and never upload plans containing sensitive metadata to public artifacts.

For disposable environments, stop autoscaling first, drain tasks, take verified backups if needed and review a destroy plan. Production ALB/RDS deletion protection must be deliberately disabled before removal. S3 buckets are not force-destroyed and the state bucket has `prevent_destroy`. Final RDS snapshot names must be made unique if a previous teardown used the same name. Do not destroy the backend before managed infrastructure/state has been safely retired.
