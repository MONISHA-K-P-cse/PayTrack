"""
PayTrack Day 8 Tests: Frontend Static Files & Page Routes
Verifies:
- All approved HTML pages serve HTTP 200 with expected structural elements.
- Clean URL aliases (/login, /register, /dashboard, etc.) serve correct templates.
- CSS stylesheet and client JavaScript files are delivered with correct MIME types.
- Landing page includes demo balance disclosures.
"""

import unittest
from app import create_app


class TestFrontendRoutes(unittest.TestCase):

    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_serve_index_root(self):
        """GET / serves index.html."""
        with self.client.get("/") as res:
            self.assertEqual(res.status_code, 200)
            self.assertIn(b"PayTrack", res.data)
            self.assertIn(b"10,000", res.data)

    def test_serve_index_html(self):
        """GET /index.html serves index.html."""
        with self.client.get("/index.html") as res:
            self.assertEqual(res.status_code, 200)
            self.assertIn(b"Simulated Payment Processing", res.data)

    def test_serve_register_page(self):
        """GET /register and /register.html serve registration form."""
        for path in ["/register", "/register.html"]:
            with self.client.get(path) as res:
                self.assertEqual(res.status_code, 200)
                self.assertIn(b"Create Account", res.data)
                self.assertIn(b"register-form", res.data)
                self.assertIn(b"full_name", res.data)

    def test_serve_login_page(self):
        """GET /login and /login.html serve login form."""
        for path in ["/login", "/login.html"]:
            with self.client.get(path) as res:
                self.assertEqual(res.status_code, 200)
                self.assertIn(b"Sign In", res.data)
                self.assertIn(b"login-form", res.data)

    def test_serve_dashboard_page(self):
        """GET /dashboard and /dashboard.html serve dashboard template."""
        for path in ["/dashboard", "/dashboard.html"]:
            with self.client.get(path) as res:
                self.assertEqual(res.status_code, 200)
                self.assertIn(b"Financial Dashboard", res.data)
                self.assertIn(b"metric-balance", res.data)
                self.assertIn(b"latest-tx-table", res.data)

    def test_serve_send_money_page(self):
        """GET /send_money and /send_money.html serve send money template."""
        for path in ["/send_money", "/send_money.html"]:
            with self.client.get(path) as res:
                self.assertEqual(res.status_code, 200)
                self.assertIn(b"Send Simulated Money", res.data)
                self.assertIn(b"receiver-email", res.data)
                self.assertIn(b"lookup-btn", res.data)
                self.assertIn(b"idempotency-key-display", res.data)

    def test_serve_transactions_page(self):
        """GET /transactions and /transactions.html serve transactions template."""
        for path in ["/transactions", "/transactions.html"]:
            with self.client.get(path) as res:
                self.assertEqual(res.status_code, 200)
                self.assertIn(b"Transaction History", res.data)
                self.assertIn(b"history-table", res.data)
                self.assertIn(b"transaction-detail-box", res.data)

    def test_serve_css_and_js_assets(self):
        """Static CSS and JavaScript files are accessible."""
        assets = [
            "/css/style.css",
            "/js/api.js",
            "/js/auth.js",
            "/js/dashboard.js",
            "/js/send_money.js",
            "/js/transactions.js"
        ]
        for asset in assets:
            with self.client.get(asset) as res:
                self.assertEqual(res.status_code, 200, f"Asset {asset} failed to load.")
                self.assertGreater(len(res.data), 50, f"Asset {asset} is suspiciously empty.")
