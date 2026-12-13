import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch
from urllib.error import URLError

import checks
import collect_docker
from monitor import Reading, TEST_READINGS, alert_text, deliver, initialize, remember


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)
        self.failure = Reading("site", "Доступность сайта", "critical", "Нет ответа.", 3)
        self.recovery = Reading("site", "Доступность сайта", "ok", "HTTP 200.")

    def pending(self):
        return [
            text for (text,) in self.db.execute(
                "SELECT text FROM notifications WHERE sent_at IS NULL ORDER BY id"
            )
        ]

    def test_requires_consecutive_failures_then_deduplicates_and_recovers(self):
        remember(self.db, [self.failure])
        remember(self.db, [self.failure])
        remember(self.db, [self.recovery])
        remember(self.db, [self.failure])
        remember(self.db, [self.failure])
        self.assertEqual(self.pending(), [])
        remember(self.db, [self.failure])
        remember(self.db, [self.failure])
        self.assertEqual(self.pending(), [alert_text(self.failure)])
        remember(self.db, [self.recovery])
        self.assertEqual(self.pending(), [alert_text(self.failure), alert_text(self.recovery)])

    def test_unsent_alert_is_retained_and_delivered_after_reconnect(self):
        reading = TEST_READINGS["telegram"]
        remember(self.db, [reading])
        with patch("monitor.send_message", side_effect=URLError(TimeoutError())) as offline:
            with self.assertLogs("monitor", level="WARNING"):
                deliver(self.db, offline)
        self.assertEqual(self.pending(), [alert_text(reading)])
        sent = []
        deliver(self.db, sent.append)
        deliver(self.db, sent.append)
        self.assertEqual(sent, [alert_text(reading)])
        self.assertEqual(self.pending(), [])

    def test_ssl_warns_each_threshold_only_once(self):
        for level in ("expires_21", "expires_7", "expires_7", "expires_2"):
            remember(self.db, [Reading("ssl", "SSL сайта", level, level)])
        self.assertEqual(len(self.pending()), 3)

    def test_ssl_reports_certbot_failure_separately_from_certificate(self):
        tls = [Reading("ssl", "SSL сайта", "ok", "Сертификат действует.")]
        with patch.object(checks, "certificate", return_value=tls), patch.object(
            checks, "read_snapshot", return_value={"certbot_result": "exit-code"}
        ):
            readings = checks.ssl_check()
        self.assertEqual([(entry.key, entry.level) for entry in readings], [
            ("ssl", "ok"), ("certbot", "critical"),
        ])

    def test_all_example_alerts_are_marked_as_tests(self):
        self.assertEqual(set(TEST_READINGS), {"site", "ssl", "telegram", "containers"})
        for reading in TEST_READINGS.values():
            self.assertIn("ТЕСТ", alert_text(reading, test=True))


class ContainerTests(unittest.TestCase):
    def test_expired_snapshot_is_not_reported_as_healthy(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "containers.json"
            path.write_text(json.dumps({"timestamp": 1, "containers": {}}))
            with patch.object(checks, "DOCKER_SNAPSHOT", path):
                self.assertEqual(checks.containers()[0].level, "critical")

    def test_restart_counts_expire_and_reset_after_replacement(self):
        previous = {
            "id": "container1",
            "restart_count": 8,
            "restart_history": [(600, 4), (900, 2)],
        }
        with patch.object(collect_docker.subprocess, "run") as docker:
            docker.return_value = CompletedProcess(
                [], 0, 'container1 9 {"Status":"running","Health":{"Status":"healthy"}}', ""
            )
            data = collect_docker.snapshot("site", previous, 1000)
            self.assertEqual(data["recent_restarts"], 3)
            docker.return_value = CompletedProcess([], 0, 'container2 0 {"Status":"running"}', "")
            data = collect_docker.snapshot("site", previous, 1000)
            self.assertEqual(data["recent_restarts"], 0)
            self.assertEqual(data["health"], "none")
