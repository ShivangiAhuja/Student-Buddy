from pathlib import Path

from django.test import SimpleTestCase
from django.urls import reverse
from dotenv import dotenv_values
from rest_framework.test import APIClient


class HealthTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = reverse("core:health")

    def test_public_health_returns_json_without_database_access(self):
        self.assertEqual(self.url, "/api/health/")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json(), {"status": "ok", "service": "student-buddy-backend"})
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_write_methods_are_rejected(self):
        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(self.url, {}, format="json")
                self.assertEqual(response.status_code, 405)

    def test_invalid_host_is_rejected(self):
        response = self.client.get(self.url, HTTP_HOST="untrusted.example")
        self.assertEqual(response.status_code, 400)


class EnvironmentExampleTests(SimpleTestCase):
    def test_example_keeps_provider_and_signing_credentials_as_placeholders(self):
        example = Path(__file__).resolve().parents[1] / ".env.example"
        values = dotenv_values(example)
        expected = {
            "DJANGO_SECRET_KEY": "replace-with-a-generated-secret-key",
            "JWT_SIGNING_KEY": "replace-with-a-generated-jwt-signing-key",
            "GROQ_API_KEY": "replace-with-your-groq-api-key",
        }
        for name, placeholder in expected.items():
            with self.subTest(variable=name):
                # Never include an accidentally pasted credential in failure output.
                self.assertTrue(values.get(name) == placeholder,
                                f"{name} must contain its public example placeholder only.")
        self.assertTrue(values.get("DB_PASSWORD", "") in {"", "replace-with-your-database-password"},
                        "DB_PASSWORD must be empty or the example placeholder.")
