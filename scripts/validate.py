#!/usr/bin/env python3
"""PR validation for the Rask package registry.

Reads CHANGED_FILES env var (newline-separated list of changed file paths)
and validates:
  1. Every new version in pkg/<name>/index.json has a matching .tar.gz
  2. The tarball checksum matches the declared checksum
  3. Version strings are valid semver
  4. The package name appears in root index.json
"""

import json
import os
import re
import sys
import tarfile
import tempfile

# Import the shared checksum implementation
sys.path.insert(0, os.path.dirname(__file__))
from checksum import compute_checksum_dir


SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def error(msg: str) -> None:
    print(f"::error::{msg}", file=sys.stderr)


def load_root_index() -> list[str]:
    path = os.path.join(REPO_ROOT, "index.json")
    with open(path) as f:
        data = json.load(f)
    return data.get("packages", [])


def validate_package_index(pkg_name: str) -> bool:
    """Validate a package's index.json and its tarballs."""
    ok = True
    pkg_dir = os.path.join(REPO_ROOT, "pkg", pkg_name)
    index_path = os.path.join(pkg_dir, "index.json")

    if not os.path.isfile(index_path):
        error(f"pkg/{pkg_name}/index.json not found")
        return False

    with open(index_path) as f:
        try:
            index = json.load(f)
        except json.JSONDecodeError as e:
            error(f"pkg/{pkg_name}/index.json: invalid JSON: {e}")
            return False

    # Check name field matches directory
    if index.get("name") != pkg_name:
        error(f"pkg/{pkg_name}/index.json: 'name' field is '{index.get('name')}', expected '{pkg_name}'")
        ok = False

    # Check package is in root index
    root_packages = load_root_index()
    if pkg_name not in root_packages:
        error(f"package '{pkg_name}' is not listed in root index.json")
        ok = False

    versions = index.get("versions", {})
    if not versions:
        error(f"pkg/{pkg_name}/index.json: no versions defined")
        return False

    for ver, meta in versions.items():
        # Validate semver
        if not SEMVER_RE.match(ver):
            error(f"pkg/{pkg_name}: '{ver}' is not valid semver")
            ok = False

        # Check tarball exists
        tarball_path = os.path.join(pkg_dir, f"{ver}.tar.gz")
        if not os.path.isfile(tarball_path):
            error(f"pkg/{pkg_name}/{ver}.tar.gz not found")
            ok = False
            continue

        # Verify checksum
        declared = meta.get("checksum", "")
        if not declared.startswith("sha256:"):
            error(f"pkg/{pkg_name} v{ver}: checksum must start with 'sha256:'")
            ok = False
            continue

        with tempfile.TemporaryDirectory() as tmp:
            try:
                with tarfile.open(tarball_path, "r:gz") as tf:
                    tf.extractall(tmp, filter="data")
            except (tarfile.TarError, OSError) as e:
                error(f"pkg/{pkg_name}/{ver}.tar.gz: failed to extract: {e}")
                ok = False
                continue

            actual = compute_checksum_dir(tmp)

        if actual != declared:
            error(f"pkg/{pkg_name} v{ver}: checksum mismatch (declared {declared}, computed {actual})")
            ok = False

        # Validate deps structure
        for dep in meta.get("deps", []):
            if "name" not in dep or "version" not in dep:
                error(f"pkg/{pkg_name} v{ver}: dep entry missing 'name' or 'version': {dep}")
                ok = False

    return ok


def main() -> None:
    changed = os.environ.get("CHANGED_FILES", "")
    if not changed.strip():
        print("No changed files, nothing to validate.")
        sys.exit(0)

    # Find which packages were touched
    pkg_names: set[str] = set()
    for path in changed.strip().splitlines():
        path = path.strip()
        # Match pkg/<name>/... patterns
        if path.startswith("pkg/"):
            parts = path.split("/")
            if len(parts) >= 2:
                pkg_names.add(parts[1])

    if not pkg_names:
        print("No package changes detected, nothing to validate.")
        sys.exit(0)

    print(f"Validating packages: {', '.join(sorted(pkg_names))}")

    all_ok = True
    for name in sorted(pkg_names):
        print(f"\n--- {name} ---")
        if validate_package_index(name):
            print(f"  OK")
        else:
            all_ok = False

    if not all_ok:
        print("\nValidation failed.", file=sys.stderr)
        sys.exit(1)

    print("\nAll packages valid.")


if __name__ == "__main__":
    main()
