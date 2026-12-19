import random
import uuid
from locust import HttpUser, task, between


class AtlasPayV2User(HttpUser):
    wait_time = between(0.2, 0.8)

    @task(1)
    def check_health(self):
        self.client.get("/health")

    @task(3)
    def list_transactions(self):
        self.client.get("/transactions?limit=50")

    @task(2)
    def create_transfer(self):
        sender = random.randint(1, 1000)
        receiver = random.randint(1, 1000)
        if receiver == sender:
            receiver = (sender % 1000) + 1

        bucket = random.random()
        if bucket < 0.6:
            amount_minor = random.randint(1000, 20000)
        elif bucket < 0.9:
            amount_minor = random.randint(20000, 150000)
        else:
            amount_minor = random.randint(150000, 500000)

        currency = random.choices(["MAD", "EUR", "USD"], weights=[70, 20, 10])[0]

        with self.client.post(
            "/transactions",
            json={
                "sender_id": sender,
                "receiver_id": receiver,
                "amount_minor": amount_minor,
                "currency_code": currency,
                "fee_minor": random.choice([0, 200, 500]),
                "idempotency_key": str(uuid.uuid4()),
            },
            catch_response=True,
        ) as resp:
            if resp.status_code in (201, 400):
                resp.success()