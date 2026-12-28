"""Exercise package states using disposable files and the verifier's public CLI."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class _ManifestTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pkg = Path(tmp.name)
        self.hub = self.pkg / "hub"
        self.hub.mkdir()
        self.saved = self.pkg / "backup"
        self.saved.mkdir()
        shutil.copyfile(Path(__file__).with_name("verify.py"), self.pkg / "verify.py")
        self.manifest = ".deploy-manifest.json"
        base = {}
        for name in ["server.py", "hub_db.py", *(f"file{i}" for i in range(16))]:
            data = f"# {name}\n".encode()
            (self.hub / name).write_bytes(data)
            base[name] = hashlib.sha256(data).hexdigest()
        original = {**base, "server.py": "0" * 64, "hub_db.py": "1" * 64}
        (self.hub / self.manifest).write_text(json.dumps(original))
        for name in ("server.py", self.manifest):
            shutil.copyfile(self.hub / name, self.saved / name)
        shutil.copyfile(self.hub / self.manifest, self.pkg / "installed-manifest.json")
        (self.pkg / "baseline.json").write_text(json.dumps(base))
        (self.pkg / "server.py").write_bytes(b"# new\n")
        base["server.py"] = hashlib.sha256(b"# new\n").hexdigest()
        (self.pkg / self.manifest).write_text(json.dumps(base))

    def check(self, error="", recovery=False):
        cmd = [sys.executable, "-B", str(self.pkg / "verify.py"), str(self.hub)]
        if recovery:
            cmd.append(str(self.saved))
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, int(bool(error)), result.stderr)
        if error:
            self.assertIn(error, result.stderr)
        else:
            self.assertIn("SHA256 verified 18 entries", result.stdout)

    def test_measured_base_and_complete_target(self):
        self.check()
        shutil.copyfile(self.pkg / "server.py", self.hub / "server.py")
        self.check("Live drift: server.py")
        self.check(recovery=True)
        shutil.copyfile(self.pkg / self.manifest, self.hub / self.manifest)
        self.check()
        shutil.copyfile(self.saved / "server.py", self.hub / "server.py")
        self.check("Live drift: server.py")
        self.check(recovery=True)

    def test_later_change_is_rejected_even_during_recovery(self):
        (self.hub / "hub_db.py").write_bytes(b"# later edit")
        self.check("Live drift: hub_db.py")
        self.check("Live drift: hub_db.py", recovery=True)

    def test_original_manifest_must_match_exactly(self):
        with (self.hub / self.manifest).open("a") as fp:
            fp.write("\n")
        self.check("Unexpected deployment manifest")

    def test_unrecognized_server_and_backup_are_rejected(self):
        (self.hub / "server.py").write_bytes(b"# other")
        self.check("Live drift: server.py", recovery=True)
        (self.saved / "server.py").write_bytes(b"# corrupted")
        self.check("Unexpected backup contents", recovery=True)

    def test_unrelated_package_change_is_rejected(self):
        path = self.pkg / self.manifest
        target = json.loads(path.read_text())
        target["hub_db.py"] = "a" * 64
        path.write_text(json.dumps(target))
        self.check("Invalid package manifests")

    def test_candidate_tampering_is_rejected(self):
        (self.pkg / "server.py").write_bytes(b"# modified")
        self.check("Invalid package manifests")


if __name__ == "__main__":
    unittest.main(verbosity=2)
