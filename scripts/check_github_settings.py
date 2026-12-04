#!/usr/bin/env python3
"""Read-only audit of the GitHub settings required by the release policy.

This tool cannot configure the repository. It is intentionally separate from
pull-request CI so that a missing owner-only setting is reported as an explicit
production blocker instead of blocking unrelated code changes.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys


def gh(path: str) -> tuple[int, object]:
    result = subprocess.run(
        ["gh", "api", path], text=True, capture_output=True, check=False)
    if result.returncode != 0:
        return result.returncode, result.stderr.strip()
    try:
        return 0, json.loads(result.stdout)
    except json.JSONDecodeError:
        return 0, result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository",
                        default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--branch", default="master")
    args = parser.parse_args()
    if not args.repository:
        raise SystemExit("--repository or GITHUB_REPOSITORY is required")

    blockers: list[str] = []
    warnings: list[str] = []

    code, repo = gh(f"repos/{args.repository}")
    if code:
        raise SystemExit(f"cannot read repository: {repo}")
    if isinstance(repo, dict) and repo.get("immutable_releases") is False:
        blockers.append("GitHub immutable releases are not enabled")
    if isinstance(repo, dict) and "immutable_releases" not in repo:
        warnings.append("GitHub API does not expose immutable_releases; verify in repository settings")

    code, protection = gh(f"repos/{args.repository}/branches/{args.branch}/protection")
    if code:
        blockers.append(f"branch {args.branch} is not protected")
    else:
        if isinstance(protection, dict):
            checks = protection.get("required_status_checks") or {}
            contexts = checks.get("contexts") or []
            if "Verify repository metadata" not in contexts:
                blockers.append("branch protection lacks the Verify repository metadata check")
            if protection.get("allow_force_pushes", {}).get("enabled"):
                blockers.append("branch protection allows force pushes")
            if protection.get("allow_deletions", {}).get("enabled"):
                blockers.append("branch protection allows branch deletion")
            if not protection.get("enforce_admins", {}).get("enabled"):
                warnings.append("branch protection does not enforce rules for administrators")

    code, rulesets = gh(f"repos/{args.repository}/rulesets")
    if code or not rulesets:
        blockers.append("no repository ruleset protects release tags")
    else:
        has_tag_rule = False
        for item in rulesets if isinstance(rulesets, list) else []:
            code, detail = gh(f"repos/{args.repository}/rulesets/{item.get('id')}")
            if code or not isinstance(detail, dict):
                continue
            conditions = detail.get("conditions", {}).get("ref_name", {})
            include = conditions.get("include", [])
            if any("refs/tags/" in str(rule) for rule in include):
                has_tag_rule = True
        if not has_tag_rule:
            blockers.append("no ruleset targets refs/tags/*")

    code, environments = gh(f"repos/{args.repository}/environments")
    names = set()
    if not code and isinstance(environments, dict):
        names = {item.get("name") for item in environments.get("environments", [])}
    for required in ("rootfs-qa", "rootfs-production"):
        if required not in names:
            blockers.append(f"environment {required} is missing")

    print(json.dumps({"repository": args.repository, "blockers": blockers,
                      "warnings": warnings}, indent=2))
    for blocker in blockers:
        print(f"BLOCKER: {blocker}", file=sys.stderr)
    return 1 if blockers else 0


if __name__ == "__main__":
    raise SystemExit(main())
