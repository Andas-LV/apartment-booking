"""Нагрузочный тест: .\tasks.ps1 load  (API должен быть запущен)."""

from locust import HttpUser, between, task


class Visitor(HttpUser):
    wait_time = between(0.5, 2)

    @task(5)
    def search(self):
        self.client.get("/api/v1/apartments", params={"city": "Алматы"})

    @task(1)
    def detail(self):
        self.client.get("/api/v1/apartments/1", name="/api/v1/apartments/[id]")
