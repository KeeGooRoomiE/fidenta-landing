import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

import app


class CtaTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(app, "DATABASE", str(Path(temp) / "requests.sqlite3")))
        app.initialize()
        self.fields = app.validate({
            "audience": "owner",
            "phone": "+7 (900) 000-00-00",
            "name": "Тест <VIP>",
            "message": "Тестовая задача & детали",
            "consent": True,
        })

    def test_limit_is_transactional_and_persists(self):
        with ThreadPoolExecutor(4) as executor:
            results = list(executor.map(lambda _: app.save_request("192.0.2.1", self.fields), range(4)))
        self.assertEqual(sum(request_id is not None for request_id, _ in results), 1)
        self.assertTrue(all(1 <= retry <= 60 for _, retry in results if retry))
        app.initialize()
        self.assertIsNone(app.save_request("192.0.2.1", self.fields)[0])
        self.assertIsNotNone(app.save_request("192.0.2.2", self.fields)[0])

    def test_consent_and_phone_are_required(self):
        with self.assertRaises(ValueError):
            app.validate({"audience": "owner", "phone": "+7 900 000 00 00"})
        with self.assertRaises(ValueError):
            app.validate({"audience": "owner", "phone": "abc", "consent": True})

    def test_delivery_runs_after_commit_and_records_the_message_id(self):
        request_id, _ = app.save_request("192.0.2.1", self.fields)

        def fake_send(request, timeout):
            with app.database() as connection:
                row = connection.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
                self.assertEqual(row["attempts"], 1)
                self.assertIsNone(row["sent_at"])
            body = json.loads(request.data)
            self.assertEqual(body["parse_mode"], "HTML")
            self.assertEqual(
                body["text"],
                "<b>Новая заявка · Собственник</b>\n\n"
                "<b>Тест &lt;VIP&gt;</b>\n"
                "+7 (900) 000-00-00 · Почта не указана\n\n"
                "<i>Тестовая задача &amp; детали</i>",
            )
            return io.BytesIO(b'{"ok":true,"result":{"message_id":123}}')

        with patch.object(app, "urlopen", side_effect=fake_send):
            self.assertTrue(app.deliver_pending())
        with app.database() as connection:
            row = connection.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
            self.assertEqual(row["telegram_message_id"], 123)
            self.assertIsNotNone(row["sent_at"])
        self.assertFalse(app.deliver_pending())

    def test_failed_delivery_stays_in_the_queue(self):
        request_id, _ = app.save_request("192.0.2.1", self.fields)
        with patch.object(app, "urlopen", side_effect=URLError("timeout")), self.assertLogs("cta"):
            self.assertTrue(app.deliver_pending())
        with app.database() as connection:
            row = connection.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
            self.assertIsNone(row["sent_at"])
            self.assertEqual(row["last_error"], "URLError")
            self.assertGreater(row["next_attempt_at"], row["last_attempt_at"])
        self.assertFalse(app.deliver_pending())
