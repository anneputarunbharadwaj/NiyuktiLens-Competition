"""Run an isolated loopback check with no vault, private input or browser account."""

import argparse
import json
import socket
import statistics
import subprocess
import sys
import time
from pathlib import Path
from threading import Thread
from urllib.request import ProxyHandler, Request, build_opener

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
PROFILE = {
    "notice": "rail-operations",
    "edition": "compare",
    "age": 31,
    "category": "OPEN",
    "qualification": "mechanical",
    "award": "by-cutoff",
}


def measure(address: str) -> dict:
    target = Request(
        address + "/api/demo/assessment",
        json.dumps(PROFILE).encode(),
        {"Content-Type": "application/json"},
        method="POST",
    )
    client = build_opener(ProxyHandler({}))
    samples = []
    for _ in range(108):
        start = time.perf_counter()
        with client.open(target, timeout=5) as response:
            data = json.load(response)
        if (
            data.get("mode") != "SYNTHETIC"
            or data.get("decision") != "NEEDS_VERIFICATION"
            or data.get("production_authorized") is not False
        ):
            raise ValueError("Unexpected assessment boundary during loopback check")
        samples.append((time.perf_counter() - start) * 1_000)
    warmed = sorted(samples[8:])
    return {
        "sample_count": len(warmed),
        "warmup_count": 8,
        "median_ms": round(statistics.median(warmed), 3),
        "p95_ms": round(warmed[94], 3),
        "scope": "single-client HTTP round trip on loopback including JSON decoding",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="Omit the optional browser run")
    parser.add_argument("--screenshots", type=Path, help="Capture the browser’s synthetic screens")
    options = parser.parse_args()
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    config = uvicorn.Config(
        "research.product_demo.api:create_app", factory=True, access_log=False, log_level="warning"
    )
    server = uvicorn.Server(config)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{listener.getsockname()[1]}"
        worker = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 20
            while worker.is_alive() and not server.started and time.monotonic() < deadline:
                time.sleep(0.1)
            if not server.started:
                raise RuntimeError("The loopback demo did not start")
            evidence = {"http": measure(address)}
            if not options.api_only:
                args = ["node", "scripts/verify_product_browser.mjs", address]
                if options.screenshots:
                    args.append(str(options.screenshots.resolve()))
                result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=90)
                if result.returncode:
                    raise RuntimeError(result.stderr)
                evidence["browser"] = json.loads(result.stdout)
            print(json.dumps(evidence, indent=2))
        finally:
            server.should_exit = True
            worker.join(timeout=8)
            if worker.is_alive():
                raise RuntimeError("The loopback demo did not stop")


if __name__ == "__main__":
    main()
