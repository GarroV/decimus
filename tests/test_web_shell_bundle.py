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


def test_base_uses_bundles_without_duplicate_source_requests():
    template = (ROOT / "src/web/templates/base.html").read_text()
    registry = json.loads((ROOT / "src/web/shell-assets.json").read_text())
    for name in ("decimus-shell.css", "decimus-shell.js", "decimus-shell-foundation.js"):
        assert template.count(f"filename='{name}'") == 1
    assert "filename='theme.js'" in template and "filename='nav-state.js'" in template
    for sources in registry.values():
        assert all(f"filename='{name}'" not in template for name in sources)
