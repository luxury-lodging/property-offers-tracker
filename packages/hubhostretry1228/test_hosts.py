"""Exercise a packaged server on an isolated home and a disposable database."""
import asyncio
import importlib
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

DNS = "example-node.example.test"
LOOPBACK = ["127.0.0.1", "127.0.0.1:*", "localhost", "localhost:*", "[::1]", "[::1]:*"]
EXPECTED = LOOPBACK + [DNS, DNS + ":*", "192.0.2.8", "192.0.2.8:*", "[2001:db8::8]", "[2001:db8::8]:*"]
READY = json.dumps({
    "Self": {"DNSName": DNS + ".", "TailscaleIPs": ["192.0.2.8", "2001:db8::8"]},
    "Peer": {"other": {"DNSName": "peer.example.test."}},
}).encode()


@unittest.skipUnless(__name__ == "__main__", "Run this file directly to isolate the hub")
class _StartupTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, *answers):
        elapsed = 0
        calls = []

        async def sleep(delay):
            nonlocal elapsed
            self.assertGreater(delay, 0)
            self.assertLessEqual(delay, min(2, 120 - elapsed))
            elapsed += delay

        def probe(cmd, *, timeout, **kwargs):
            nonlocal elapsed
            self.assertEqual(cmd[1:], ["status", "--json"])
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, min(3, 120 - elapsed))
            if not cmd[0].endswith("/Tailscale"):
                raise FileNotFoundError()
            calls.append(elapsed)
            self.assertLessEqual(len(calls), 61)
            answer = answers[min(len(calls), len(answers)) - 1]
            if answer is TimeoutError:
                elapsed += timeout
                raise subprocess.TimeoutExpired(cmd, timeout)
            if answer is None:
                raise subprocess.CalledProcessError(1, cmd)
            return answer

        clock = Mock(monotonic=lambda: elapsed)
        loop = Mock(wraps=asyncio, sleep=sleep)
        with (
            patch.object(server, "time", clock, create=True),
            patch.object(server, "asyncio", loop, create=True),
            patch.object(subprocess, "check_output", side_effect=probe),
            patch.object(server.MCPServer, "streamable_http_app", autospec=True) as transport,
            self.assertLogs("agent-mcp-hub", logging.INFO) as logs,
        ):
            app = server.create_app()
            await app.on_start()
        settings = transport.call_args.kwargs["transport_security"]
        self.assertTrue(settings.enable_dns_rebinding_protection)
        self.assertEqual(settings.allowed_origins, [])
        self.assertIn("Allowed hosts: " + str(settings.allowed_hosts), "\n".join(logs.output))
        return settings.allowed_hosts, calls, elapsed, logs.records

    async def test_late_ready(self):
        hosts, calls, elapsed, logs = await self.exercise(None, None, READY)
        self.assertCountEqual(hosts, EXPECTED)
        self.assertEqual(calls, [0, 2, 4])
        self.assertEqual(elapsed, 4)
        self.assertEqual(sum("attempt" in r.getMessage().lower() for r in logs), 3)

    async def test_ready_on_first_try(self):
        hosts, calls, elapsed, logs = await self.exercise(READY)
        self.assertCountEqual(hosts, EXPECTED)
        self.assertEqual((calls, elapsed), ([0], 0))
        self.assertFalse(any(r.levelno >= logging.WARNING for r in logs))

    async def test_never_ready(self):
        hosts, calls, elapsed, logs = await self.exercise(None)
        self.assertCountEqual(hosts, LOOPBACK)
        self.assertEqual(elapsed, 120)
        self.assertEqual(calls, list(range(0, 120, 2)))
        self.assertTrue(any(r.levelno == logging.WARNING and "loopback" in r.getMessage().lower() for r in logs))

    async def test_timed_out_probes_share_the_same_deadline(self):
        hosts, _, elapsed, _ = await self.exercise(TimeoutError)
        self.assertCountEqual(hosts, LOOPBACK)
        self.assertEqual(elapsed, 120)

    async def test_incomplete_records_do_not_leak_into_success(self):
        hosts, calls, _, _ = await self.exercise(
            b'{"Self":{"DNSName":"","TailscaleIPs":["192.0.2.9"]}}',
            b'not-json', b'{"Self":null}', b'{"Self":{"DNSName":null}}', READY,
        )
        self.assertCountEqual(hosts, EXPECTED)
        self.assertEqual(calls, [0, 2, 4, 6, 8])

    async def test_wildcard_names_never_become_allowed(self):
        hosts, _, _, _ = await self.exercise(
            b'{"Self":{"DNSName":"*"}}',
            b'{"Self":{"DNSName":"*.example.test.","TailscaleIPs":["*"]}}',
        )
        self.assertCountEqual(hosts, LOOPBACK)


if __name__ == "__main__":
    source = Path(__file__).resolve().parent
    hub = Path.home() / "agent-mcp-hub"
    snapshot = os.environ.get("HUB_TEST_SNAPSHOT")
    with tempfile.TemporaryDirectory(prefix="hub-hosts-") as directory:
        root = Path(directory)
        for module in hub.glob("*.py"):
            if module.name != "server.py":
                shutil.copyfile(module, root / module.name)
        shutil.copyfile(source / "server.py", root / "server.py")
        shutil.copyfile(hub / "environments.yaml", root / "environments.yaml")
        if snapshot:
            shutil.copyfile(snapshot, root / "copy.db")
        os.environ.clear()
        os.environ.update(HOME=directory, HUB_DB_PATH=str(root / "copy.db"), PATH=os.defpath)
        os.chdir(root)
        sys.path.insert(0, directory)
        with (
            patch("hub_db.WebhookWorker.start"),
            patch("agent_webhooks.AgentWebhookWorker.start"),
            patch("dispatcher.WorkerDispatcher.startup", new_callable=AsyncMock),
        ):
            with patch("subprocess.check_output", return_value=READY):
                server = importlib.import_module("server")
            if Path(server.__file__).resolve() != (root / "server.py").resolve():
                raise RuntimeError("Test did not load the isolated server")
            unittest.main(verbosity=2)
