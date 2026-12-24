"""Prepare a complete preview edition from the canonical methodology file registry."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from src.domain.config import DATA_FILES, REQUIRED_DATA_FILES


def snapshot(source: Path, destination: Path) -> dict[str, str]:
    """Copy an edition atomically; refuse missing required files or source changes."""
    missing = [name for name in REQUIRED_DATA_FILES if not (source / name).is_file()]
    if missing:
        raise ValueError("Missing methodology files: " + ", ".join(missing))
    if destination.exists():
        raise FileExistsError(destination)
    digests = {
        name: hashlib.sha256((source / name).read_bytes()).hexdigest()
        for name in DATA_FILES
        if (source / name).is_file()
    }
    staging = Path(tempfile.mkdtemp(prefix=".preview-methodology-", dir=destination.parent))
    try:
        for name, digest in digests.items():
            shutil.copyfile(source / name, staging / name)
            (staging / name).chmod(0o644)
            if hashlib.sha256((staging / name).read_bytes()).hexdigest() != digest:
                raise ValueError("Methodology changed while copying")
        current = {
            name: hashlib.sha256((source / name).read_bytes()).hexdigest()
            for name in DATA_FILES
            if (source / name).is_file()
        }
        if current != digests:
            raise ValueError("Methodology changed while copying")
        staging.chmod(0o755)
        os.replace(staging, destination)
        return digests
    finally:
        if staging.exists():
            shutil.rmtree(staging)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(snapshot(args.source, args.destination), sort_keys=True))
