import pytest

from kasauti import paths
from kasauti.playground import site


@pytest.fixture(autouse=True)
def built_site(tmp_path, monkeypatch):
    """A stand-in for the built dashboard, so the handler is tested without a JS build."""
    (tmp_path / "index.html").write_text("<!doctype html><title>Kasauti</title>", encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "n1.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(site, "WEB", tmp_path)
    return tmp_path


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


def test_web_root_prefers_lambda_bundle_then_build_then_public(tmp_path, monkeypatch):
    engine, web_app = tmp_path / "engine", tmp_path / "web"
    (web_app / "public").mkdir(parents=True)
    monkeypatch.setattr(paths, "ENGINE", engine)
    monkeypatch.setattr(paths, "WEB_APP", web_app)
    assert paths.web_root() == web_app / "public"
    (web_app / "dist").mkdir()
    (web_app / "dist" / "index.html").write_text("x", encoding="utf-8")
    assert paths.web_root() == web_app / "dist"
    (engine / "web").mkdir(parents=True)
    assert paths.web_root() == engine / "web"


@pytest.mark.parametrize("page", ["evidence", "benchmarks", "aws-evidence"])
def test_dashboard_directory_entry_points(built_site, page):
    (built_site / page).mkdir()
    html = f"<!doctype html><title>{page}</title>"
    (built_site / page / "index.html").write_text(html, encoding="utf-8")

    for path in (f"/{page}", f"/{page}/"):
        response = site.lambda_handler(ev(path))
        assert response["statusCode"] == 200
        assert response["body"] == html


def test_next_export_authorizes_exact_inline_scripts_and_serves_branded_404(built_site):
    (built_site / "_next").mkdir()
    source = '<script>abc</script><script src="/_next/app.js"></script>'
    (built_site / "index.html").write_text(source, encoding="utf-8")
    (built_site / "404.html").write_text("<h1>Page not found</h1>", encoding="utf-8")

    response = site.lambda_handler(ev("/"))
    policy = response["headers"]["Content-Security-Policy"]
    assert "script-src 'self' 'sha256-ungWv48Bz+pBQUDeXa4iI7ADYaOWF3qctBD/YfIAFa0='" in policy
    assert "'unsafe-inline'" not in policy.split("script-src", 1)[1]

    missing = site.lambda_handler(ev("/missing"))
    assert missing["statusCode"] == 404
    assert "Page not found" in missing["body"]
