#!/usr/bin/env python3
"""Verify a NimoteCode schema-v1 Ed25519 RootFS manifest and local assets."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    args = parser.parse_args()
    envelope = json.loads(args.manifest.read_text())
    if envelope.get("schemaVersion") != 1 or envelope.get("algorithm") != "Ed25519":
        raise SystemExit("unsupported envelope")
    payload_bytes = base64.b64decode(envelope["payload"], validate=True)
    signature = base64.b64decode(envelope["signature"], validate=True)
    raw_key = base64.b64decode(args.public_key.read_text().strip(), validate=True)
    if len(raw_key) != 32 or len(signature) != 64:
        raise SystemExit("invalid Ed25519 key or signature length")
    Ed25519PublicKey.from_public_bytes(raw_key).verify(signature, payload_bytes)
    payload = json.loads(payload_bytes)
    if canonical(payload) != payload_bytes:
        raise SystemExit("payload is not canonical JSON")
    distro = payload["id"]
    for architecture in ("arm64", "amd64"):
        item = payload["architectures"][architecture]
        path = args.assets / f"{distro}-minimal-{architecture}.tgz"
        if not str(item["archiveUrl"]).startswith("https://"):
            raise SystemExit(f"non-HTTPS URL for {architecture}")
        if path.stat().st_size != item["compressedSize"]:
            raise SystemExit(f"size mismatch: {path}")
        if digest(path) != item["sha256"]:
            raise SystemExit(f"SHA-256 mismatch: {path}")
        print(f"verified {distro}/{architecture}: {item['sha256']}")
    print("manifest signature and both architecture assets verified")


if __name__ == "__main__":
    main()
