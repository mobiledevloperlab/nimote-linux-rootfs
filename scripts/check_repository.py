#!/usr/bin/env python3
"""Fail closed on repository policy and inventory mistakes."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def fail(message: str) -> None:
    raise SystemExit(message)


inventory = json.loads((ROOT / "inventory/assets.json").read_text())
if inventory.get("schemaVersion") != 1:
    fail("unsupported inventory schema")
assets = inventory.get("assets", [])
expected = {(distro, architecture) for distro in
            ("ubuntu", "debian", "alpine", "kali")
            for architecture in ("arm64", "amd64")}
actual = {(item.get("distribution"), item.get("architecture")) for item in assets}
if actual != expected or len(assets) != len(expected):
    fail(f"inventory matrix mismatch: {sorted(actual)}")
names = [item["releaseName"] for item in assets]
if len(names) != len(set(names)):
    fail("duplicate release asset name")
for item in assets:
    if not re.fullmatch(r"[0-9a-f]{64}", item.get("sha256", "")):
        fail(f"invalid SHA-256 for {item.get('releaseName')}")
    if item.get("compressedSize", 0) <= 0 or item.get("extractedSize", 0) <= 0:
        fail(f"invalid size for {item.get('releaseName')}")

decoded_keys = []
for name in ("qa-ed25519-public.b64", "stable-ed25519-public.b64"):
    path = ROOT / "keys" / name
    if not path.exists():
        continue
    try:
        raw = base64.b64decode(path.read_text().strip(), validate=True)
    except Exception as error:
        fail(f"invalid Base64 public key {path}: {error}")
    if len(raw) != 32:
        fail(f"public key is not raw Ed25519-32: {path}")
    decoded_keys.append((name, raw))
if len(decoded_keys) == 2 and decoded_keys[0][1] == decoded_keys[1][1]:
    fail("QA and stable public keys must differ")

private_pattern = re.compile(br"BEGIN [A-Z0-9 ]*PRIVATE KEY")
for path in ROOT.rglob("*"):
    if not path.is_file() or ".git" in path.parts:
        continue
    if private_pattern.search(path.read_bytes()):
        fail(f"private key material found: {path.relative_to(ROOT)}")

print("repository policy and 4x2 asset matrix verified")
