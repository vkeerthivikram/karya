import os
from locust import HttpUser, task, constant


class BoardUser(HttpUser):
    wait_time = constant(0.1)

    def on_start(self):
        assert self.host == "http://127.0.0.1:8193"
        self.client.headers.update(
            {
                "Cookie": "__session=" + os.environ["KARYA_TEST_COOKIE"],
                "X-Karya": "1",
                "X-Karya-View": "board:1",
            }
        )

    @task
    def board(self):
        self.client.get("/api/state")
