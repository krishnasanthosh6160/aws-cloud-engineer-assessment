"""AWS CLI v2 deployment helper. Uses current short-lived AWS credentials."""
import json
import os
import subprocess
import time
import urllib.request


def aws(*args):
    result = subprocess.run(["aws", *args, "--output", "json", "--no-cli-pager"], check=True, capture_output=True, text=True)
    return json.loads(result.stdout) if result.stdout.strip() else {}


def revision(source, image):
    task = aws("ecs", "describe-task-definition", "--task-definition", source)["taskDefinition"]
    allowed = {"family", "taskRoleArn", "executionRoleArn", "networkMode", "containerDefinitions",
               "volumes", "placementConstraints", "requiresCompatibilities", "cpu", "memory",
               "runtimePlatform", "ephemeralStorage"}
    task = {key: value for key, value in task.items() if key in allowed}
    for container in task["containerDefinitions"]:
        container["image"] = image
    return aws("ecs", "register-task-definition", "--cli-input-json", json.dumps(task))["taskDefinition"]["taskDefinitionArn"]


def smoke(url):
    for attempt in range(12):
        try:
            with urllib.request.urlopen(url.rstrip("/") + "/ready", timeout=10) as response:
                if response.status == 200 and json.load(response).get("status") == "ready":
                    return
        except Exception:
            pass
        time.sleep(5)
    raise RuntimeError("Readiness smoke test failed")


def main():
    cluster, service = os.environ["ECS_CLUSTER"], os.environ["ECS_SERVICE"]
    image = os.environ["IMAGE_URI"]
    if "@sha256:" not in image:
        raise ValueError("Deploy an immutable image digest")
    original = aws("ecs", "describe-services", "--cluster", cluster, "--services", service)["services"][0]
    previous, previous_count = original["taskDefinition"], original["desiredCount"]
    task = revision(os.getenv("APP_TASK_FAMILY", previous), image)
    migration = revision(os.environ["MIGRATION_TASK_FAMILY"], image)
    assign_public_ip = os.getenv("ECS_ASSIGN_PUBLIC_IP", "DISABLED").upper()
    if assign_public_ip not in {"ENABLED", "DISABLED"}:
        raise ValueError("ECS_ASSIGN_PUBLIC_IP must be ENABLED or DISABLED")

    subnets = [s.strip() for s in os.environ["APP_SUBNETS"].split(",") if s.strip()]
    if not subnets:
        raise ValueError("APP_SUBNETS must contain at least one subnet ID")

    network = {"awsvpcConfiguration": {
        "subnets": subnets,
        "securityGroups": [os.environ["APP_SECURITY_GROUP"]],
        "assignPublicIp": assign_public_ip
    }}
    started = aws("ecs", "run-task", "--cluster", cluster, "--task-definition", migration,
                  "--launch-type", "FARGATE", "--network-configuration", json.dumps(network))
    if started.get("failures") or not started.get("tasks"):
        raise RuntimeError("Migration task could not start")
    migration_arn = started["tasks"][0]["taskArn"]
    aws("ecs", "wait", "tasks-stopped", "--cluster", cluster, "--tasks", migration_arn)
    completed = aws("ecs", "describe-tasks", "--cluster", cluster, "--tasks", migration_arn)["tasks"][0]
    if not completed.get("containers") or any(c.get("exitCode") != 0 for c in completed["containers"]):
        raise RuntimeError("Migration failed; inspect migration CloudWatch logs. Service was not changed.")
    try:
        aws("ecs", "update-service", "--cluster", cluster, "--service", service,
            "--task-definition", task, "--desired-count", str(max(2, previous_count)))
        aws("ecs", "wait", "services-stable", "--cluster", cluster, "--services", service)
        active = aws("ecs", "describe-services", "--cluster", cluster, "--services", service)["services"][0]
        if active["taskDefinition"] != task or any(d.get("rolloutState") != "COMPLETED" for d in active["deployments"]):
            raise RuntimeError("Deployment rolled back or did not complete")
        smoke(os.environ["API_URL"])
    except Exception:
        print("Deployment failed; restoring previous task definition and desired count.")
        aws("ecs", "update-service", "--cluster", cluster, "--service", service,
            "--task-definition", previous, "--desired-count", str(previous_count))
        aws("ecs", "wait", "services-stable", "--cluster", cluster, "--services", service)
        raise
    print(json.dumps({"deployed_task_definition": task, "previous_task_definition": previous}))


if __name__ == "__main__":
    main()
