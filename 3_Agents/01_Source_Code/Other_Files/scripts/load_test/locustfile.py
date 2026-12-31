"""Load test (plan section 13): citizens filing typed complaints and tracking them, officers working the queue.

Run from a teammate's laptop (NOT the server) with scripts/load_test/run.sh. Uses only demo data.
The per-IP spam limit must be raised on the target for this test (staging: SUBMIT_LIMIT_PER_IP=100000).
"""
from __future__ import annotations

import os
import random
import uuid

from locust import HttpUser, between, task

OFFICER_TOKEN = os.environ.get("OFFICER_TOKEN", "")
INSECURE = os.environ.get("INSECURE") == "1"  # laptop only: Caddy's self-signed certificate
TEXTS = [
    "Garbage not collected for four days near the vegetable market; very bad smell.",
    "Pothole on the main road near the bus stand; two-wheelers keep falling.",
    "No water supply in our lane since yesterday morning.",
    "Street light not working near the school gate; children walk home in the dark.",
    "Drain overflowing onto the road after last night's rain.",
]
CATS = ["C003", "C001", "C006", "C009", "C004"]
TALUKAS = ["Degloor", "Mukhed", "Naigaon", "Biloli", "Kandhar"]


class Citizen(HttpUser):
    weight = 4
    wait_time = between(1, 3)

    def on_start(self):
        self.client.verify = not INSECURE
        self.links: list[str] = []

    @task(3)
    def file_complaint(self):
        i = random.randrange(len(TEXTS))
        r = self.client.post("/api/v1/grievances", name="POST /grievances", json={
            "name": "Load Test", "mobile": f"97{uuid.uuid4().int % 10**8:08d}", "language": "en",
            "complaint_text": f"{TEXTS[i]} (load test {uuid.uuid4().hex[:6]})", "category_id": CATS[i],
            "taluka": random.choice(TALUKAS), "confidence": 0.9, "consent": True, "email": "citizen.test@example.com"})
        if r.status_code in (200, 201) and r.json().get("tracking_link"):
            self.links.append(r.json()["tracking_link"].rsplit("/", 1)[-1])

    @task(4)
    def track(self):
        if self.links:
            self.client.get(f"/api/v1/status/track/{random.choice(self.links)}", name="GET /status/track/{token}")

    @task(2)
    def categories(self):
        self.client.get("/api/v1/categories", name="GET /categories")


class Officer(HttpUser):
    weight = 1
    wait_time = between(2, 5)

    def on_start(self):
        self.client.verify = not INSECURE

    @task(3)
    def queue(self):
        if OFFICER_TOKEN:
            self.client.get("/api/v1/grievances?limit=25", name="GET /grievances (officer queue)",
                            headers={"Authorization": f"Bearer {OFFICER_TOKEN}"})

    @task(1)
    def health(self):
        self.client.get("/api/v1/health/ready", name="GET /health/ready")
