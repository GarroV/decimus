"""Install the pinned Linux Chrome for Testing used by the Glovo reader.

Build-time only; no credentials. The archive is verified before extraction.
"""

from __future__ import annotations

import hashlib
import platform
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

VERSION = "154.0.8037.57"
SHA256 = "ceee2972074d441ea7c4ba8bcc0eaab77e7e87680f6653d73d3065851fe10302"
URL = (
    f"https://storage.googleapis.com/chrome-for-testing-public/{VERSION}/linux64/chrome-linux64.zip"
)
DESTINATION = Path("/opt/chrome-for-testing")


def main() -> None:
    if platform.machine().lower() not in {"x86_64", "amd64"}:
        raise RuntimeError("The pinned Linux CFT build requires amd64")
    with tempfile.TemporaryDirectory() as work:
        archive = Path(work) / "chrome.zip"
        with urllib.request.urlopen(URL, timeout=120) as response, archive.open("wb") as target:
            shutil.copyfileobj(response, target)
        with archive.open("rb") as content:
            digest = hashlib.file_digest(content, "sha256").hexdigest()
        if digest != SHA256:
            raise ValueError("Chrome for Testing archive checksum mismatch")
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(DESTINATION)
            for entry in bundle.infolist():
                mode = entry.external_attr >> 16
                if mode & 0o111:
                    (DESTINATION / entry.filename).chmod(0o755)
    (DESTINATION / "chrome-linux64/chrome").chmod(0o755)


if __name__ == "__main__":
    main()
