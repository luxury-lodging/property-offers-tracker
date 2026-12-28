"""Check the measured hub state, or the complete candidate, before any installation."""
import hashlib
import json
from pathlib import Path
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(hub, pkg, backup=None):
    server = "server.py"
    manifest = ".deploy-manifest.json"
    original = (pkg / "installed-manifest.json").read_bytes()
    baseline = json.loads((pkg / "baseline.json").read_bytes())
    candidate = (pkg / manifest).read_bytes()
    target = json.loads(candidate)
    if (len(baseline) != 18 or json.loads(original).keys() != baseline.keys()
            or server not in baseline or target != {**baseline, server: digest(pkg / server)}
            or target == baseline or original == candidate):
        sys.exit("Invalid package manifests or candidate server")
    compile((pkg / server).read_bytes(), server, "exec")
    current = (hub / manifest).read_bytes()
    if current not in (original, candidate):
        sys.exit("Unexpected deployment manifest")
    expected = baseline if current == original else target
    if backup is not None:
        if ((backup / manifest).read_bytes() != original or digest(backup / server) != baseline[server]):
            sys.exit("Unexpected backup contents")
    for name, wanted in expected.items():
        actual = digest(hub / name)
        if backup is not None and name == server and actual in (baseline[server], target[server]):
            continue
        if actual != wanted:
            sys.exit("Live drift: " + name)
    state = "recovery" if backup is not None else "baseline" if current == original else "target"
    print(f"SHA256 verified {len(expected)} entries ({state})")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit("Usage: verify.py HUB [RECOVERY_BACKUP]")
    verify(Path(sys.argv[1]), Path(__file__).resolve().parent,
           Path(sys.argv[2]) if len(sys.argv) == 3 else None)
