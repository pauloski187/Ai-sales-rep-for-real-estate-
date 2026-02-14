"""Test all API endpoints to ensure they work."""

import requests

BASE_URL = "http://127.0.0.1:8000"

print("Testing All API Endpoints\n")

endpoints = [
    ("GET", "/health", None),
    ("GET", "/api/leads", None),
    ("GET", "/api/analytics/dashboard-stats", None),
    ("GET", "/api/lead-sources", None),
    ("GET", "/api/ai-activity", None),
    ("GET", "/api/appointments", None),
    ("GET", "/api/conversations", None),
    ("POST", "/api/chat", {"message": "Hello", "session_id": "test"}),
]

for method, endpoint, payload in endpoints:
    try:
        if method == "GET":
            response = requests.get(f"{BASE_URL}{endpoint}", timeout=15)
        else:
            response = requests.post(f"{BASE_URL}{endpoint}", json=payload, timeout=30)

        status = "OK" if response.status_code == 200 else "FAIL"
        print(f"[{status}] {method} {endpoint} - Status: {response.status_code}")

        if response.status_code != 200:
            print(f"  Error: {response.text[:150]}")
    except Exception as e:
        print(f"[FAIL] {method} {endpoint} - Error: {str(e)[:150]}")

print("\nAll endpoint tests complete!")
