import json
import os
import urllib.request
from uuid import uuid4

base = os.getenv("API_URL", "http://127.0.0.1:8000")
headers = {"X-API-Key": os.getenv("API_KEY", "local-development-api-key-change-me"),
           "Idempotency-Key": str(uuid4()), "Content-Type": "application/json"}
payload = json.dumps({"customer_id": "smoke-test", "currency": "USD", "items": [
    {"sku": "TEST", "quantity": 2, "unit_price_cents": 250}]}).encode()


def create():
    with urllib.request.urlopen(urllib.request.Request(base + "/orders", data=payload, headers=headers), timeout=15) as response:
        assert response.status == 201
        return json.load(response)


first, replay = create(), create()
assert first == replay and first["total_cents"] == 500
with urllib.request.urlopen(urllib.request.Request(base + "/orders/" + first["id"], headers=headers), timeout=15) as response:
    assert json.load(response) == first
print("Create, replay and retrieval passed")
