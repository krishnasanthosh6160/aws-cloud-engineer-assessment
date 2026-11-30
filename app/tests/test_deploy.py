import pytest

from scripts import deploy


@pytest.mark.parametrize("failure", [None, "migration", "rollout", "smoke"])
def test_deployment_safety(monkeypatch, failure):
    for key, value in {"ECS_CLUSTER": "cluster", "ECS_SERVICE": "service", "IMAGE_URI": "repo@sha256:abc",
                       "MIGRATION_TASK_FAMILY": "migration", "APP_SUBNETS": "subnet-a,subnet-b",
                       "APP_SECURITY_GROUP": "sg-app", "API_URL": "https://example.com"}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(deploy, "revision", lambda source, image: "migration-new" if source == "migration" else "app-new")
    updates = []
    describes = 0

    def aws(*args):
        nonlocal describes
        if args[1] == "describe-services":
            describes += 1
            task = "app-old" if describes == 1 or failure == "rollout" else "app-new"
            return {"services": [{"taskDefinition": task, "desiredCount": 3, "deployments": [{"rolloutState": "COMPLETED"}]}]}
        if args[1] == "run-task":
            return {"tasks": [{"taskArn": "migration-arn"}]}
        if args[1] == "describe-tasks":
            return {"tasks": [{"containers": [{"exitCode": 1 if failure == "migration" else 0}]}]}
        if args[1] == "update-service":
            updates.append(args[args.index("--task-definition") + 1])
        return {}

    def smoke(url):
        if failure == "smoke":
            raise RuntimeError("smoke failure")

    monkeypatch.setattr(deploy, "aws", aws)
    monkeypatch.setattr(deploy, "smoke", smoke)
    if failure:
        with pytest.raises(RuntimeError):
            deploy.main()
    else:
        deploy.main()
    assert updates == ([] if failure == "migration" else ["app-new", "app-old"] if failure else ["app-new"])


def test_revision_omits_readonly_fields(monkeypatch):
    registered = []

    def aws(*args):
        if args[1] == "describe-task-definition":
            return {"taskDefinition": {"family": "orders", "revision": 7, "status": "ACTIVE",
                "taskDefinitionArn": "old", "containerDefinitions": [{"name": "api", "image": "old"}]}}
        registered.append(args[-1])
        return {"taskDefinition": {"taskDefinitionArn": "new"}}

    monkeypatch.setattr(deploy, "aws", aws)
    assert deploy.revision("orders", "repo@sha256:new") == "new"
    assert '"revision"' not in registered[0]
    assert "repo@sha256:new" in registered[0]
