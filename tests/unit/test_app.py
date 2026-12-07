import os
import unittest
from unittest.mock import patch

import django
from django.contrib.staticfiles import finders
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.settings")
django.setup()

from app.urls import health_route  # noqa: E402


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.client = Client()

    def test_home(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Get your invite", response.content)
        self.assertIn(b'assets/sim.css', response.content)

    def test_home_and_health_reject_post(self):
        self.assertEqual(self.client.post("/", {"email": "student@trojans.dsu.edu"}).status_code, 405)
        self.assertEqual(self.client.post("/healthz").status_code, 405)

    def test_unapproved_host_is_rejected(self):
        self.assertEqual(self.client.get("/", HTTP_HOST="unapproved.example").status_code, 400)
        self.assertEqual(self.client.get("/healthz", HTTP_HOST="unapproved.example").status_code, 400)

    def test_page_assets_are_available_to_staticfiles(self):
        for name in ("sim.css", "sim.js", "api.js", "index.js", "check-email.js", "main.js", "dsu-logo.png"):
            self.assertIsNotNone(finders.find(name))

    def test_status_api_contract(self):
        for path in ("/api/status/", "/api/status"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"status": "available"})
            self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(self.client.post("/api/status/").status_code, 405)
        self.assertEqual(self.client.post("/api/status").status_code, 405)
        self.assertEqual(self.client.get("/api/status/", HTTP_HOST="unapproved.example").status_code, 400)

    def test_health_reports_deployed_version(self):
        with patch.dict(os.environ, {"APP_VERSION": "f" * 40}):
            self.assertEqual(self.client.get("/healthz").json(), {"status": "ok", "version": "f" * 40})

    def test_unknown_route_is_not_health(self):
        self.assertEqual(self.client.get("/missing").status_code, 404)

    def test_response_headers(self):
        response = self.client.get("/")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_health_endpoint_can_be_configured(self):
        with patch.dict(os.environ, {"HEALTH_PATH": "/readyz"}):
            self.assertEqual(health_route().pattern._route, "readyz")
