import random
from locust import HttpUser, task, between


class AtlasPayV1User(HttpUser):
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
            amount = round(random.uniform(10, 200), 2)
        elif bucket < 0.9:
            amount = round(random.uniform(200, 1500), 2)
        else:
            amount = round(random.uniform(1500, 5000), 2)

        with self.client.post(
            "/transactions",
            json={
                "sender_id": sender,
                "receiver_id": receiver,
                "amount": amount,
            },
            catch_response=True,
        ) as resp:
            # Insufficient balance is a valid business rejection, not a server error
            if resp.status_code in (201, 400):
                resp.success()