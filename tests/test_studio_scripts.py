"""Static syntax checks for the standalone Northstar Studio browser scripts."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path

import pytest

import pytest


class InlineScripts(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_script = False
        self.external = False
        self.current: list[str] = []
        self.scripts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            self.in_script = True
            self.external = any(key.lower() == "src" for key, _ in attrs)
            self.current = []

    def handle_data(self, data):
        if self.in_script and not self.external:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.in_script:
            source = "".join(self.current).strip()
            if source:
                self.scripts.append(source)
            self.in_script = False
            self.external = False
            self.current = []


def test_studio_inline_scripts_parse_with_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is unavailable; browser script syntax check skipped.")
    html_path = Path(__file__).parents[1] / "app" / "index.html"
    parser = InlineScripts()
    parser.feed(html_path.read_text(encoding="utf-8"))
    assert parser.scripts, "No inline scripts found in Studio app."
    for index, source in enumerate(parser.scripts):
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as script:
            script.write(source)
            script.flush()
            result = subprocess.run(
                [node, "--check", script.name],
                check=False,
                capture_output=True,
                text=True,
                timeout=20,
            )
        assert result.returncode == 0, f"Inline script {index} failed syntax check: {result.stderr}"


def test_studio_exposes_encrypted_portable_backup_controls():
    html = (Path(__file__).parents[1] / "app" / "index.html").read_text(encoding="utf-8")
    assert 'id="secureBackup"' in html
    assert "AES-GCM" in html
    assert "PBKDF2" in html
    assert "310000" in html
    assert "SHA-256" in html


def test_mediaos_dashboard_inline_scripts_parse_with_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is unavailable; browser script syntax check skipped.")
    html_path = Path(__file__).parents[1] / "mediaos" / "static" / "index.html"
    parser = InlineScripts()
    parser.feed(html_path.read_text(encoding="utf-8"))
    assert parser.scripts, "No inline scripts found in MediaOS dashboard."
    for index, source in enumerate(parser.scripts):
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as script:
            script.write(source)
            script.flush()
            result = subprocess.run(
                [node, "--check", script.name],
                check=False,
                capture_output=True,
                text=True,
                timeout=20,
            )
        assert result.returncode == 0, f"Dashboard script {index} failed syntax check: {result.stderr}"


def test_mediaos_dashboard_exposes_agnes_flash_submission():
    html = (Path(__file__).parents[1] / "mediaos" / "static" / "index.html").read_text(encoding="utf-8")
    assert "Agnes Flash neural video" in html
    assert "/submit-agnes-flash-video" in html
    assert 'id="agnesReferences"' in html
    assert 'id="agnesAspect"' in html
