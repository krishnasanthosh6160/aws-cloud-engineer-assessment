"""Initialize an empty application secret without exposing generated credentials."""
import argparse
import json
import secrets

import boto3


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("secret_arn")
    args = parser.parse_args()

    session = boto3.Session()
    client = session.client("secretsmanager")

    metadata = client.describe_secret(SecretId=args.secret_arn)

    if metadata.get("VersionIdsToStages"):
        raise SystemExit(
            "Secret already contains a value; use a reviewed rotation procedure."
        )

    value = {
        "username": "orders_app",
        "password": secrets.token_urlsafe(36),
        "api_key": secrets.token_urlsafe(36),
    }

    client.put_secret_value(
        SecretId=args.secret_arn,
        SecretString=json.dumps(value),
    )

    print("Application secret initialized. Retrieve API key only through an authorized secret reader.")


if __name__ == "__main__":
    main()
