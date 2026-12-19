from __future__ import annotations

import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def _command(*args: str) -> str | None:
    try:
        completed = subprocess.run(
            args,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    output = completed.stdout.strip()
    return output or completed.stderr.strip() or None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


TRACKED_FILES = [
    "src/pseudonym_lab/synthetic.py",
    "src/pseudonym_lab/detectors.py",
    "src/pseudonym_lab/llm_detector.py",
    "src/pseudonym_lab/ollama_detector.py",
    "src/pseudonym_lab/pseudonymizer.py",
    "src/pseudonym_lab/metrics.py",
    "src/pseudonym_lab/utility.py",
    "scripts/run_scie_experiment.py",
    "scripts/run_detector_comparison.py",
    "docs/experiment_protocol.md",
]
MANIFEST = ROOT / "artifacts" / "reproducibility_manifest.json"


def update_hashes(reason: str) -> None:
    """Refresh only ``file_sha256`` and keep the recorded run environment.

    Regenerating the whole manifest on another machine would overwrite the
    environment of the machine that produced the results, so hash-only updates
    are logged in ``file_sha256_update_log`` instead.
    """

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    old = manifest.get("file_sha256", {})
    new = {path: _sha256(ROOT / path) for path in TRACKED_FILES if (ROOT / path).exists()}
    changed = {
        path: {"old": old.get(path), "new": digest}
        for path, digest in new.items()
        if old.get(path) != digest
    }
    if not changed:
        print("file_sha256 already current")
        return
    manifest["file_sha256"] = new
    manifest.setdefault("file_sha256_update_log", []).append(
        {"reason": reason, "changed": changed}
    )
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"updated {len(changed)} hash(es) in {MANIFEST}")


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == "--update-hashes":
        reason = " ".join(sys.argv[2:]).strip()
        if not reason:
            raise SystemExit("usage: collect_reproducibility.py --update-hashes <reason>")
        update_hashes(reason)
        return
    tracked_files = TRACKED_FILES
    package_versions = {}
    for package in ("torch", "transformers", "accelerate", "pytest"):
        try:
            module = __import__(package)
            package_versions[package] = getattr(module, "__version__", "unknown")
        except ImportError:
            package_versions[package] = None

    manifest = {
        "purpose": "Reproducibility manifest; no raw text or vault mapping included.",
        "python": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "package_versions": package_versions,
        "cuda": _command(
            sys.executable,
            "-c",
            (
                "import torch; "
                "print({'available': torch.cuda.is_available(), "
                "'version': torch.version.cuda, "
                "'device_count': torch.cuda.device_count()})"
            ),
        ),
        "ollama_version": _command("ollama", "--version"),
        "ollama_list": _command("ollama", "list"),
        "network_policy": {
            "configured_base_url": "http://127.0.0.1:11434",
            "external_llm_api": False,
        },
        "file_sha256": {
            path: _sha256(ROOT / path)
            for path in tracked_files
            if (ROOT / path).exists()
        },
    }
    output = MANIFEST
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(output)


if __name__ == "__main__":
    main()
