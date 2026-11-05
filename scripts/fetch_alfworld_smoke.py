"""Prepare the official training trial used by the ALFWorld smoke test."""

import hashlib
import os
import tempfile
import zlib
from pathlib import Path
from urllib.request import Request, urlopen

import yaml


def fetch_member(target: Path, url: str, byte_range: list[int], sha256: str) -> None:
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == sha256:
        print(f"Cached {target.name}")
        return

    first, last = byte_range
    length = last - first + 1
    request = Request(url, headers={"Range": f"bytes={first}-{last}", "Accept-Encoding": "identity"})
    with urlopen(request, timeout=30) as response:
        content_range = response.headers.get("Content-Range", "")
        if response.status != 206 or not content_range.startswith(f"bytes {first}-{last}/"):
            raise RuntimeError(f"Server did not honor the byte range for {target.name}")
        compressed = response.read(length + 1)
    if len(compressed) != length:
        raise ValueError(f"Incomplete byte range for {target.name}")

    content = zlib.decompress(compressed, -zlib.MAX_WBITS)
    if hashlib.sha256(content).hexdigest() != sha256:
        raise ValueError(f"SHA-256 mismatch for {target.name}")

    with tempfile.TemporaryDirectory(dir=target.parent) as temp_dir:
        pending = Path(temp_dir) / target.name
        pending.write_bytes(content)
        pending.replace(target)
    print(f"Fetched {target.name} ({length} bytes compressed, {len(content)} bytes verified)")


def main() -> None:
    if not os.environ.get("ALFWORLD_DATA"):
        raise SystemExit("Set ALFWORLD_DATA or run this script with docker compose.")
    config = yaml.safe_load(Path("configs/alfworld-smoke.yaml").read_text(encoding="utf-8"))
    trial = Path(os.path.expandvars(config["dataset"]["data_path"]))
    trial.mkdir(parents=True, exist_ok=True)
    for name, source in config["smoke_files"].items():
        fetch_member(trial / name, **source)


if __name__ == "__main__":
    main()
