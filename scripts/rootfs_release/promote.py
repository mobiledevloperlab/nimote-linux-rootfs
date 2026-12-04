#!/usr/bin/env python3
"""Promote QA-tested archive bytes to a stable channel without rebuilding."""

from __future__ import annotations

import copy
from pathlib import Path

from .common import (
    ARCHITECTURES,
    DISTRIBUTIONS,
    archive_name,
    load_json,
    manifest_asset_name,
    require,
    tag_for,
    write_json,
)
from .manifest import envelope_for, verify_envelope, validate_payload


def promote_manifests(qa_dir: Path, config: dict, qa_version: str,
                      stable_version: str, issued_at: int, base_url: str,
                      qa_public_key, stable_private_key,
                      output_dir: Path) -> dict:
    qa_dir = Path(qa_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    base_url = base_url.rstrip("/")
    stable_tag = tag_for("stable", stable_version)
    require(base_url.rstrip("/").endswith("/" + stable_tag),
            "stable base URL must contain the stable tag")
    payloads = {}
    for distro in DISTRIBUTIONS:
        path = qa_dir / manifest_asset_name(distro)
        require(path.is_file(), f"missing QA manifest: {path}")
        qa_payload = verify_envelope(load_json(path), qa_public_key)
        validate_payload(qa_payload, config, "qa", qa_version,
                         archive_dir=qa_dir)
        payload = copy.deepcopy(qa_payload)
        payload["releaseVersion"] = stable_version
        payload["issuedAt"] = issued_at
        for architecture in ARCHITECTURES:
            payload["architectures"][architecture]["archiveUrl"] = \
                f"{base_url}/{archive_name(config, distro, architecture)}"
        validate_payload(payload, config, "stable", stable_version,
                         archive_dir=qa_dir)
        write_json(output_dir / manifest_asset_name(distro),
                   envelope_for(payload, stable_private_key))
        payloads[distro] = payload
    return payloads
