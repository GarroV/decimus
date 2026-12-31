"""The image serves current built assets, and the shell requests each common bundle once."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_shell_bundle_matches_current_sources_and_build_inputs():
    manifest = json.loads((ROOT / "src/web/static/shell-assets.manifest.json").read_text())
    for group in ("inputs", "outputs"):
        for path, digest in manifest[group].items():
            assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, (
                f"{path}: rebuild the common shell with npm run build:web"
            )
