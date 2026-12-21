import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cf_settings import credentials, settings, zone_name
from cloudflare_waf import main


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / ".env"
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_literal_file(self):
        self.path.write_text("# test\nCF_DOMAIN='example.com'\nCF_API_TOKEN=\"a=b\"\n", encoding="utf-8-sig")
        self.assertEqual(settings(self.path)["CF_DOMAIN"], "example.com")
        self.assertEqual(credentials(settings(self.path)), {"Authorization": "Bearer a=b"})
        os.environ["CF_API_TOKEN"] = "override"
        self.assertEqual(credentials(settings(self.path))["Authorization"], "Bearer override")

    def test_partial_key(self):
        self.path.write_text("CF_API_EMAIL=test@example.com\nCF_API_KEY=\n")
        with patch("sys.stdin.isatty", return_value=True), patch("getpass.getpass", return_value="test") as ask:
            self.assertEqual(credentials(settings(self.path))["X-Auth-Key"], "test")
            ask.assert_called_once()

    def test_no_terminal(self):
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(ValueError):
            credentials(settings(self.path))

    def test_invalid(self):
        for raw in ("https://example.com", "example.com/path", "a..b"):
            with self.assertRaises(ValueError):
                zone_name(raw)
        self.path.write_text("CF_API_KEY='private\n")
        with self.assertRaises(ValueError) as error:
            settings(self.path)
        self.assertNotIn("private", str(error.exception))

    def test_wizard(self):
        for answer in ("", "yes"):
            api = Mock(side_effect=[[{"name": "example.com", "id": "a" * 32}], None, None, {}])
            output = io.StringIO()
            with patch("sys.argv", ["cloudflare_waf.py"]), patch("sys.stdin.isatty", return_value=True), \
                    patch("cloudflare_waf.settings", return_value=settings(self.path)), \
                    patch("cloudflare_waf.client", return_value=api), patch("sys.stdout", output), \
                    patch("getpass.getpass", return_value="private"), \
                    patch("builtins.input", side_effect=["example.com", "", "2", "test@example.com", answer]):
                main()
            self.assertNotIn("private", output.getvalue())
            self.assertEqual([call.args[0] for call in api.call_args_list],
                             ["GET", "GET"] + (["GET", "POST"] if answer else []))

    def test_saved_token_preview(self):
        self.path.write_text("CF_API_TOKEN=private\nCF_DOMAIN=example.com\n")
        api = Mock(side_effect=[[{"name": "example.com", "id": "a" * 32}], None])
        with patch("sys.argv", ["cli", "--preview"]), patch("sys.stdout", io.StringIO()), \
                patch("cloudflare_waf.settings", return_value=settings(self.path)), \
                patch("cloudflare_waf.client", return_value=api), patch("builtins.input", side_effect=AssertionError):
            main()
        self.assertEqual(api.call_count, 2)
