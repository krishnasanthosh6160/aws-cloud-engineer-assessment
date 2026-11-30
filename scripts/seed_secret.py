"""Create initial application credentials in an existing empty secret; never print values."""
import argparse
import json
import secrets
import subprocess


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("secret_arn")
    args = parser.parse_args()
    result = subprocess.run(["aws", "secretsmanager", "describe-secret", "--secret-id", args.secret_arn,
                             "--output", "json"], check=True, capture_output=True, text=True)
    if json.loads(result.stdout).get("VersionIdsToStages"):
        raise SystemExit("Secret already contains a value; use a reviewed rotation procedure.")
    value = json.dumps({"username": "orders_app", "password": secrets.token_urlsafe(36), "api_key": secrets.token_urlsafe(36)})
    # CLI request is passed on stdin, keeping credentials out of process arguments and disk.
    request = json.dumps({"SecretId": args.secret_arn, "SecretString": value})
    subprocess.run(["aws", "secretsmanager", "put-secret-value", "--cli-input-json", "file:///dev/stdin"],
                   input=request, text=True, check=True, stdout=subprocess.DEVNULL)
    print("Application secret initialized. Retrieve API key only through an authorized secret reader.")


if __name__ == "__main__":
    main()
