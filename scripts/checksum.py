#!/usr/bin/env python3
"""Compute a Rask package checksum.

Usage:
    python3 checksum.py <tarball>       Compute checksum from a .tar.gz archive
    python3 checksum.py -d <directory>  Compute checksum from a directory

The algorithm matches compiler/crates/rask-resolve/src/lockfile.rs (compute_checksum):
  1. Recursively find all .rk files (excluding build.rk, hidden dirs, build/, vendor/)
  2. Sort by relative path
  3. For each file: sha256.update(relative_path_bytes); sha256.update(file_content_bytes)
  4. Output: sha256:<hex_digest>
"""

import hashlib
import os
import sys
import tarfile
import tempfile


SKIP_DIRS = frozenset(("build", "vendor"))


def compute_checksum_dir(pkg_dir: str) -> str:
    """Compute checksum from a directory on disk."""
    h = hashlib.sha256()
    files: list[str] = []

    for root, dirs, fnames in os.walk(pkg_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        for f in fnames:
            if f.endswith(".rk") and f != "build.rk":
                rel = os.path.relpath(os.path.join(root, f), pkg_dir)
                files.append(rel)

    for f in sorted(files):
        h.update(f.encode())
        h.update(open(os.path.join(pkg_dir, f), "rb").read())

    return f"sha256:{h.hexdigest()}"


def compute_checksum_tarball(tarball_path: str) -> str:
    """Extract a tarball to a temp dir and compute checksum."""
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(tarball_path, "r:gz") as tf:
            tf.extractall(tmp, filter="data")
        return compute_checksum_dir(tmp)


def main() -> None:
    if len(sys.argv) == 2:
        path = sys.argv[1]
        if not os.path.isfile(path):
            print(f"error: {path} is not a file", file=sys.stderr)
            sys.exit(1)
        print(compute_checksum_tarball(path))
    elif len(sys.argv) == 3 and sys.argv[1] == "-d":
        path = sys.argv[2]
        if not os.path.isdir(path):
            print(f"error: {path} is not a directory", file=sys.stderr)
            sys.exit(1)
        print(compute_checksum_dir(path))
    else:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
