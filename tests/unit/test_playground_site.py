import re

import pytest

from kasauti.playground import site


def ev(path, method="GET"):
    return {"rawPath": path, "requestContext": {"http": {"method": method, "path": path}}, "headers": {}}


def test_root_serves_dashboard_with_security_headers(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<title>Kasauti</title>", encoding="utf-8")
    monkeypatch.setattr(site, "STATIC_ROOT", tmp_path)
    r = site.lambda_handler(ev("/"))
    assert r["statusCode"] == 200 and r["headers"]["Content-Type"] == "text/html"
    assert "default-src 'self'" in r["headers"]["Content-Security-Policy"]
    assert r["headers"]["X-Content-Type-Options"] == "nosniff"


def test_path_traversal_and_missing_files_are_404():
    for p in ("/../pyproject.toml", "/..%2f..%2fetc/passwd", "/data/../../README.md", "/nope.html"):
        assert site.lambda_handler(ev(p))["statusCode"] == 404


def test_api_paths_go_to_the_playground_api(monkeypatch):
    monkeypatch.setattr(site, "api_handler", lambda e, c=None: {"statusCode": 299, "body": "api"})
    assert site.lambda_handler(ev("/api/playground/presets"))["statusCode"] == 299
    assert site.lambda_handler(ev("/api/playground/verify", "POST"))["statusCode"] == 299


def test_post_to_static_is_rejected():
    assert site.lambda_handler(ev("/index.html", "POST"))["statusCode"] == 405


@pytest.mark.skipif(not (site.STATIC_ROOT / "index.html").is_file(), reason="requires bun run build")
def test_built_dashboard_assets_and_public_pages_are_served():
    page = site.lambda_handler(ev("/"))
    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', page["body"])
    assert any(asset.endswith(".js") for asset in assets)
    assert any(asset.endswith(".css") for asset in assets)
    for asset in assets:
        assert site.lambda_handler(ev(asset))["statusCode"] == 200

    for path in ("/data/n1.json", "/playground/", "/verify/", "/verify/sample/envelope.json"):
        assert site.lambda_handler(ev(path))["statusCode"] == 200

    for path in ("/playground", "/verify"):
        response = site.lambda_handler(ev(path))
        assert response["statusCode"] == 308
        assert response["headers"]["Location"] == path + "/"
    assert site.lambda_handler(ev("/src/main.tsx"))["statusCode"] == 404
