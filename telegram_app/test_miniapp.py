import base64
from unittest.mock import patch

from django.core import signing
from django.http import HttpResponse
from django.test import RequestFactory, TestCase

from config.basic_auth import SiteBasicAuthMiddleware

from .miniapp import COOKIE, add_bridge
from .models import AllowedUser
from .tests import signed_data

ENV = {"TELEGRAM_BOT_TOKEN": "test-token", "TELEGRAM_ALLOWED_IDS": "",
       "SITE_USERNAME": "ustoz", "SITE_PASSWORD": "parol"}


class MiniAppAccessTests(TestCase):
    def setUp(self):
        env = patch.dict("os.environ", ENV)
        env.start()
        self.addCleanup(env.stop)
        self.site = SiteBasicAuthMiddleware(lambda request: HttpResponse("ok"))

    def open(self, path="/dashboard", method="get", cookie=None):
        request = getattr(RequestFactory(), method)(path)
        if cookie:
            request.COOKIES[COOKIE] = cookie
        return self.site(request).status_code

    def enter(self, **extra):
        return self.client.post("/telegram/session/", {"init_data": signed_data(777), **extra})

    def test_site_stays_closed_without_access(self):
        self.assertEqual(self.open(), 401)
        self.assertEqual(self.open(cookie="777"), 401)
        self.assertEqual(self.open("/api/word-native/tests/?tgk=soxta"), 401)

    def test_forged_signature_is_rejected(self):
        response = self.client.post("/telegram/session/", {
            "init_data": signed_data(777).replace("777", "778"), "username": "ustoz", "password": "parol"})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn(COOKIE, response.cookies)

    def test_password_is_needed_only_once(self):
        self.assertTrue(self.enter().json()["login"])
        self.assertEqual(self.enter(username="ustoz", password="xato").status_code, 401)
        self.assertFalse(AllowedUser.objects.exists())
        self.assertEqual(self.enter(username="ustoz", password="parol").status_code, 200)
        response = self.enter()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.open(cookie=response.cookies[COOKIE].value), 200)

    def test_unset_site_password_never_pairs(self):
        with patch.dict("os.environ", {"SITE_USERNAME": "", "SITE_PASSWORD": ""}):
            self.assertEqual(self.enter(username="", password="x").status_code, 401)

    def test_file_link_opens_only_that_file(self):
        path = "/api/word-native/tests/5/questions.pdf/?titulsiz=1"
        self.assertEqual(self.client.post("/telegram/link/", {"path": path}).status_code, 403)
        self.client.cookies[COOKIE] = signing.dumps(777, salt="tg-session")
        self.assertEqual(self.client.post("/telegram/link/", {"path": "/admin/"}).status_code, 400)
        url = self.client.post("/telegram/link/", {"path": path}).content.decode()
        self.assertEqual(self.open(url), 200)
        self.assertEqual(self.open(url, "post"), 401)
        self.assertEqual(self.open(url.replace("/5/", "/6/")), 401)
        with patch("telegram_app.miniapp.LINK_AGE", -1):
            self.assertEqual(self.open(url), 401)

    def test_bridge_is_added_only_inside_telegram(self):
        html = b"<html><head></head></html>"
        request = RequestFactory().get("/dashboard")
        self.assertEqual(add_bridge(request, html), html)
        request.COOKIES[COOKIE] = signing.dumps(777, salt="tg-session")
        self.assertIn(b"/telegram/bridge.js", add_bridge(request, html))

    def test_browser_login_still_works(self):
        header = "Basic " + base64.b64encode(b"ustoz:parol").decode()
        request = RequestFactory().get("/dashboard", HTTP_AUTHORIZATION=header)
        self.assertEqual(self.site(request).status_code, 200)
