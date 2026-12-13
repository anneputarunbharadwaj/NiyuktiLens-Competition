"""Check the exact release history and optional archive against the demo inventory."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile

from build_demo_release import PUBLIC_FILES, git

BASELINE = "c4685d515de93f0b16459f83f7f49c90ad8873f8"
PREPUBLICATION = "eaead2caef2c932224a3520606cead4a6964a98a"
INVENTORY = frozenset(PUBLIC_FILES) | {
    ".github/workflows/release.yml",
    ".gitignore",
    "pyproject.toml",
    "research/product_demo/test_api.py",
    "scripts/audit_release.py",
    "scripts/build_demo_release.py",
    "scripts/run_mutations.py",
}
PHASE4C_DOCUMENTS = {
    "docs/submission/JUDGE_DEMO.md",
    "docs/submission/JUDGING_EVIDENCE.md",
    "docs/submission/THIRD_PARTY_NOTICES.md",
    "docs/verification/PHASE_4C_FINAL_SUBMISSION_READINESS.md",
}
PREPUBLICATION_INVENTORY = INVENTORY - {"LICENSE"}
BASELINE_INVENTORY = (PREPUBLICATION_INVENTORY - PHASE4C_DOCUMENTS) | {
    "docs/verification/PHASE_4B_RELEASE_READINESS.md"
}
PRIOR_INVENTORIES = {
    BASELINE: BASELINE_INVENTORY,
    PREPUBLICATION: PREPUBLICATION_INVENTORY,
}
TEXT_FLAGS = (
    re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{35,}"),
    re.compile(rb"(?:AKIA|ASIA)[A-Z0-9]{16}|sk-(?:proj-)?[A-Za-z0-9_-]{32,}"),
    re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(rb"https?://[^/\s:@]+:[^/\s@]{4,}@"),
    re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(rb"(?:[A-Za-z]:[/\\]Users[/\\]|/home/[A-Za-z0-9_-]+/)", re.IGNORECASE),
)


def inspect_png(path: str, data: bytes) -> None:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"Invalid screenshot signature at {path}")
    cursor = 8
    while cursor + 12 <= len(data):
        length = int.from_bytes(data[cursor : cursor + 4], "big")
        kind = data[cursor + 4 : cursor + 8]
        cursor += length + 12
        if kind in {b"tEXt", b"iTXt", b"zTXt", b"eXIf"}:
            raise ValueError(f"Unexpected screenshot metadata at {path}")
        if kind == b"IEND" and cursor == len(data):
            return
    raise ValueError(f"Incomplete screenshot at {path}")


def inspect_blob(path: str, data: bytes) -> None:
    if path.endswith(".png"):
        inspect_png(path, data)
        return
    data.decode("utf-8")
    if (
        b"\0" in data
        or data.startswith((b"%PDF-", b"PK\x03\x04", b"version https://git-lfs.github.com/spec/v1"))
        or any(flag.search(data) for flag in TEXT_FLAGS)
    ):
        raise ValueError(f"Restricted content marker at {path}")


def audit_history(commit: str) -> dict[str, bytes]:
    pending = [commit]
    visited = set()
    roots = set()
    release_blobs = {}
    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        headers, message = git("cat-file", "commit", current).split(b"\n\n", 1)
        parents = [
            line.split()[1].decode() for line in headers.splitlines() if line.startswith(b"parent ")
        ]
        if len(parents) > 1:
            raise ValueError("Release ancestry must be linear")
        if not parents:
            roots.add(current)
        pending.extend(parents)
        for line in headers.splitlines():
            if line.startswith((b"author ", b"committer ")) and not re.search(
                rb"<[0-9]+\+[A-Za-z0-9-]+@users\.noreply\.github\.com> ", line
            ):
                raise ValueError("Use the configured GitHub no-reply commit identity")
        if any(flag.search(message) for flag in TEXT_FLAGS):
            raise ValueError("Restricted content marker in a release commit message")
        expected = PRIOR_INVENTORIES.get(current, INVENTORY)
        files = {}
        for entry in git("ls-tree", "-r", "-z", current).rstrip(b"\0").split(b"\0"):
            meta, name = entry.split(b"\t", 1)
            mode, kind, oid = meta.split()
            path = name.decode()
            if path not in expected or mode != b"100644" or kind != b"blob":
                raise ValueError(f"Unexpected release path or Git mode at {path}")
            data = git("cat-file", "blob", oid.decode())
            inspect_blob(path, data)
            files[path] = data
        if files.keys() != expected:
            raise ValueError("Release commit inventory differs from the allowlist")
        if current == commit:
            release_blobs = files
    if roots != {BASELINE}:
        raise ValueError("Expected the independently reviewed Phase 4B release root")
    if commit != BASELINE and PREPUBLICATION not in visited:
        raise ValueError("Expected the approved Phase 4C preparation commit")
    print(
        f"Checked {len(visited)} release commits and {len(release_blobs)} allowlisted head files."
    )
    return release_blobs


def audit_zip(archive: Path, commit: str, blobs: dict[str, bytes]) -> str:
    with ZipFile(archive) as package:
        names = package.namelist()
        expected = set(PUBLIC_FILES) | {"MANIFEST.json"}
        if len(names) != len(expected) or set(names) != expected:
            raise ValueError("Unexpected or duplicate ZIP paths")
        manifest = json.loads(package.read("MANIFEST.json"))
        files = manifest["files"]
        if manifest["source_commit"] != commit or files.keys() != set(PUBLIC_FILES):
            raise ValueError("ZIP manifest does not bind the exact release commit and inventory")
        for path, metadata in files.items():
            data = package.read(path)
            if data != blobs[path] or metadata != {
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
            }:
                raise ValueError(f"ZIP file differs from the audited Git object at {path}")
    return hashlib.sha256(archive.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit")
    parser.add_argument("--zip", type=Path)
    parser.add_argument("--checksum", type=Path)
    args = parser.parse_args()
    if re.fullmatch(r"[0-9a-f]{40}", args.commit) is None:
        parser.error("provide the exact release Git commit hash")
    if args.checksum and not args.zip:
        parser.error("--checksum requires --zip")
    blobs = audit_history(args.commit)
    if args.zip:
        digest = audit_zip(args.zip, args.commit, blobs)
        print(f"Verified ZIP SHA-256 {digest}")
        if args.checksum:
            with args.checksum.open("x", encoding="utf-8", newline="\n") as receipt:
                receipt.write(f"{digest}  {args.zip.name}\n")


if __name__ == "__main__":
    main()
