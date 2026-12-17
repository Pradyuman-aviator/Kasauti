from kasauti.playground import site


def ev(path, method="GET"):
    return {"rawPath": path, "requestContext": {"http": {"method": method, "path": path}}, "headers": {}}


def test_root_serves_dashboard_with_security_headers():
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
