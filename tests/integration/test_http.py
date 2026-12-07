import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from wsgiref.simple_server import make_server

import django
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from django.test import override_settings

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.settings")
django.setup()


class HTTPIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.static_directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.static_directory.cleanup)
        cls.static_settings = override_settings(STATIC_ROOT=cls.static_directory.name)
        cls.static_settings.enable()
        cls.addClassCleanup(cls.static_settings.disable)
        call_command("collectstatic", interactive=False, verbosity=0)
        cls.server = make_server("127.0.0.1", 0, get_wsgi_application())
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(3)
        cls.server.server_close()

    def test_health_over_real_http(self):
        with urllib.request.urlopen(self.base + "/healthz", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.load(response)["status"], "ok")

    def test_application_over_real_http(self):
        with urllib.request.urlopen(self.base + "/", timeout=3) as response:
            body = response.read()
            self.assertIn(b"Get your invite", body)
            self.assertIn(b'id="server-status"', body)
            self.assertIn(b'assets/index.js', body)

    def test_status_api_over_real_http(self):
        for path in ("/api/status/", "/api/status"):
            with urllib.request.urlopen(self.base + path, timeout=3) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response), {"status": "available"})

    def test_assets_over_real_http(self):
        for name, content_type in (("sim.css", "text/css"), ("sim.js", "text/javascript"),
                                   ("api.js", "text/javascript"), ("index.js", "text/javascript"),
                                   ("dsu-logo.png", "image/png")):
            with urllib.request.urlopen(self.base + "/assets/" + name, timeout=3) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(response.headers["Content-Type"].startswith(content_type))
                self.assertTrue(response.read())

    def test_error_over_real_http(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(self.base + "/missing", timeout=3)
        self.assertEqual(caught.exception.code, 404)
        caught.exception.close()

    def test_post_does_not_submit_invitation(self):
        # A form POST without a CSRF token is refused (403) before any view runs.
        # Invitations are requested through POST /api/auth/request-link instead.
        request = urllib.request.Request(self.base + "/", data=b"email=student%40trojans.dsu.edu")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 403)
        caught.exception.close()

    def test_unapproved_host_is_rejected_before_static_assets(self):
        for path in ("/", "/assets/sim.css"):
            request = urllib.request.Request(self.base + path, headers={"Host": "unapproved.example"})
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request, timeout=3)
            self.assertEqual(caught.exception.code, 400)
            caught.exception.close()
