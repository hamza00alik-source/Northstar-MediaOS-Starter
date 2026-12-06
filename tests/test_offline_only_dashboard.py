from pathlib import Path


def test_legacy_dashboard_has_no_hosted_ai_generation_controls():
    html = (Path(__file__).parents[1] / "mediaos" / "static" / "index.html").read_text(encoding="utf-8")
    for forbidden in ("Agnes", "Cloudflare", "/submit-video", "/poll-video", "/providers/agnes"):
        assert forbidden.lower() not in html.lower()
