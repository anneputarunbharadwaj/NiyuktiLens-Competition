"""Export a reviewable demo ZIP from an exact commit without copying Git history."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FILES = (
    "README.md",
    "AGENTS.md",
    "LICENSE",
    "requirements.lock",
    "src/niyuktilens/__init__.py",
    "src/niyuktilens/engine.py",
    "src/niyuktilens/evidence.py",
    "src/niyuktilens/models.py",
    "research/product_demo/__init__.py",
    "research/product_demo/api.py",
    "research/product_demo/fixtures.py",
    "research/product_demo/web/index.html",
    "research/product_demo/web/styles.css",
    "research/product_demo/web/app.js",
    "scripts/run_demo_checks.py",
    "scripts/verify_product_browser.mjs",
    "docs/submission/DEMO_RELEASE_EVIDENCE.md",
    "docs/submission/JUDGE_DEMO.md",
    "docs/submission/JUDGING_EVIDENCE.md",
    "docs/submission/THIRD_PARTY_NOTICES.md",
    "docs/verification/PHASE_4C_FINAL_SUBMISSION_READINESS.md",
    "docs/verification/screenshots/workspace-desktop.png",
    "docs/verification/screenshots/assessment-desktop.png",
    "docs/verification/screenshots/evidence-desktop.png",
    "docs/verification/screenshots/workspace-mobile.png",
)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT)


def add(archive: ZipFile, path: str, content: bytes) -> None:
    entry = ZipInfo(path, (1980, 1, 1, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, content, compress_type=ZIP_STORED)


def write_release(commit: str, output: Path) -> None:
    manifest = {}
    with ZipFile(output, mode="x") as archive:
        for source in PUBLIC_FILES:
            row = git("ls-tree", commit, "--", source).split(maxsplit=3)
            if len(row) != 4 or row[0] not in (b"100644", b"100755") or row[1] != b"blob":
                raise ValueError(f"Expected a regular allowlisted file at {source}")
            content = git("cat-file", "blob", row[2].decode("ascii"))
            manifest[source] = {
                "sha256": hashlib.sha256(content).hexdigest(),
                "bytes": len(content),
            }
            add(archive, source, content)
        add(
            archive,
            "MANIFEST.json",
            (json.dumps({"source_commit": commit, "files": manifest}, indent=2) + "\n").encode(),
        )


def smoke_release(archive_path: Path, commit: str, target: Path) -> None:
    expected = set(PUBLIC_FILES)
    with ZipFile(archive_path) as archive:
        names = archive.namelist()
        if len(names) != len(expected) + 1 or set(names) != expected | {"MANIFEST.json"}:
            raise ValueError("Release archive entries differ from the allowlist")
        manifest = json.loads(archive.read("MANIFEST.json"))
        if manifest["source_commit"] != commit or set(manifest["files"]) != expected:
            raise ValueError("Release manifest does not match the commit and allowlist")
        for name, recorded in manifest["files"].items():
            content = archive.read(name)
            if recorded != {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}:
                raise ValueError(f"Release manifest mismatch for {name}")
        archive.extractall(target)
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    subprocess.run(
        [sys.executable, "scripts/run_demo_checks.py", "--api-only"],
        cwd=target,
        env=environment,
        timeout=45,
        check=True,
    )


def build(commit: str, output: Path, *, smoke: bool = False) -> str:
    if re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise ValueError("Use the exact lowercase Git commit hash")
    if git("cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("The export must identify a commit")
    with TemporaryDirectory(prefix=".niyuktilens-release-", dir=output.parent) as directory:
        staging = Path(directory)
        archive = staging / "release.zip"
        write_release(commit, archive)
        if smoke:
            smoke_release(archive, commit, staging / "extracted")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        # Both operations publish complete bytes and fail when the destination exists.
        if os.name == "nt":
            archive.rename(output)
        else:
            os.link(archive, output)
    return digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--smoke", action="store_true", help="Verify and run the extracted demo")
    args = parser.parse_args()
    digest = build(args.commit, args.archive, smoke=args.smoke)
    print(json.dumps({"archive": args.archive.name, "sha256": digest}))


if __name__ == "__main__":
    main()
