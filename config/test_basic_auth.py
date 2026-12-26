import base64
from unittest.mock import patch

from django.test import RequestFactory, TestCase

from api.views import word_native_test_list_api
from config.basic_auth import SiteBasicAuthMiddleware


class SiteBasicAuthTests(TestCase):
    def test_site_credentials_do_not_trigger_django_basic_auth(self):
        with patch.dict("os.environ", {"SITE_USERNAME": "admin", "SITE_PASSWORD": "site-password"}):
            middleware = SiteBasicAuthMiddleware(word_native_test_list_api)
        credentials = base64.b64encode(b"admin:site-password").decode()
        request = RequestFactory().get(
            "/api/word-native/tests/", HTTP_AUTHORIZATION=f"Basic {credentials}"
        )
        self.assertEqual(middleware(request).status_code, 200)

    def test_wrong_site_password_is_rejected(self):
        with patch.dict("os.environ", {"SITE_USERNAME": "admin", "SITE_PASSWORD": "site-password"}):
            middleware = SiteBasicAuthMiddleware(word_native_test_list_api)
        request = RequestFactory().get("/api/word-native/tests/")
        self.assertEqual(middleware(request).status_code, 401)
