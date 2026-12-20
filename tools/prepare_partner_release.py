"""Prepare source overlays against exact running images; never build or deploy.

Run on the approved Linux host from the pushed candidate checkout. Only project
sources are copied. Conflicts stop preparation. Secrets and database contents
are never read. See docs/operations/2026-12-20-partner-readiness.md.
"""

from __future__ import annotations

# ruff: noqa: S603, S607 -- fixed git/docker argv, trusted checkout, no shell.
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path


def command(*args: str) -> bytes:
    return subprocess.check_output(args)


def prepare(source: Path, baseline: str, output: Path) -> dict[str, object]:
    if sys.platform == "darwin":
        raise RuntimeError("Run on the approved remote Linux host; no Docker on this Mac")
    if output.exists():
        raise FileExistsError(output)
    if command("git", "-C", str(source), "status", "--porcelain").strip():
        raise RuntimeError("Candidate checkout must be clean")
    revision = command("git", "-C", str(source), "rev-parse", "HEAD").decode().strip()
    files = (
        command(
            "git",
            "-C",
            str(source),
            "diff",
            "--name-only",
            "--diff-filter=ACM",
            baseline,
            revision,
            "--",
            "src",
            "tools/seed_open_demo.py",
            "pyproject.toml",
        )
        .decode()
        .splitlines()
    )
    if not files:
        raise RuntimeError("No candidate source changes")
    output.mkdir(parents=True, mode=0o700)
    manifest: dict[str, object] = {
        "source": revision,
        "baseline": baseline,
        "prepared_at": datetime.now(UTC).isoformat(),
        "components": {},
        "production_changed": False,
        "images_built": False,
    }
    components = {}
    rollback = {}
    for component in ("web", "walk", "bot", "mcp"):
        container = f"decimus-{component}-1"
        image = command("docker", "inspect", container, "--format", "{{.Image}}").decode().strip()
        root = output / component / "rootfs"
        root.mkdir(parents=True)
        hashes = {}
        merged = []
        for name in files:
            ours = source / name
            if not ours.is_file() or ours.is_symlink():
                raise RuntimeError(f"Regular source file required: {name}")
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            baseline_file = subprocess.run(
                ["git", "-C", str(source), "show", f"{baseline}:{name}"],
                capture_output=True,
                check=False,
            ).stdout
            current = output / "runtime-source"
            copied = subprocess.run(
                ["docker", "cp", f"{container}:/app/{name}", str(current)],
                capture_output=True,
                check=False,
            )
            runtime_file = current.read_bytes() if copied.returncode == 0 else b""
            if copied.returncode and baseline_file:
                raise RuntimeError(f"Cannot read running source: {component}/{name}")
            content = ours.read_bytes()
            if runtime_file != baseline_file:
                base = output / "base-source"
                other = output / "candidate-source"
                base.write_bytes(baseline_file)
                other.write_bytes(content)
                current.write_bytes(runtime_file)
                result = subprocess.run(
                    ["git", "merge-file", "-p", str(other), str(base), str(current)],
                    capture_output=True,
                    check=False,
                )
                if result.returncode:
                    raise RuntimeError(f"Resolve source conflict: {component}/{name}")
                content = result.stdout
                merged.append(name)
            target.write_bytes(content)
            hashes[name] = hashlib.sha256(content).hexdigest()
        (output / component / "Dockerfile").write_text(
            f"FROM {image}\nUSER root\nCOPY rootfs/ /app/\nUSER 10001:10001\n"
        )
        components[component] = {"base_image": image, "sha256": hashes, "merged": merged}
        rollback[component] = {"image": image}
    for name in ("runtime-source", "base-source", "candidate-source"):
        (output / name).unlink(missing_ok=True)
    manifest["components"] = components
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (output / "rollback-before-enrollment.json").write_text(
        json.dumps({"services": rollback}, indent=2)
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path.cwd())
    parser.add_argument("--baseline", default="94ed4e8d")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.source.resolve(), args.baseline, args.output.resolve())
    print(json.dumps({"source": result["source"], "output": str(args.output), "deployed": False}))


if __name__ == "__main__":
    main()
