"""ToolNest — run with:  python app.py   then open http://127.0.0.1:5000"""
import os

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

try:
    from .config import Config
    from .services.errors import ApiError
    from .services.files import remove_dir
    from . import api
except ImportError:
    from config import Config
    from services.errors import ApiError
    from services.files import remove_dir
    import api

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)
PAGES = os.path.join(PROJECT_ROOT, "frontend", "pages")
STATIC = os.path.join(PROJECT_ROOT, "frontend", "static")


def tool_slugs():
    d = os.path.join(PAGES, "tools")
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".html"))


def create_app():
    app = Flask(__name__, static_folder=STATIC, static_url_path="/static")
    app.config.from_object(Config)
    if Config.BEHIND_PROXY:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.register_blueprint(api.bp)

    # ---------------- pages
    def page(path):
        resp = send_from_directory(PAGES, path)
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @app.get("/")
    def home():
        return page("index.html")

    for name in ("about", "privacy", "contact"):
        app.add_url_rule(f"/{name}", name, (lambda n: lambda: page(n + ".html"))(name))

    @app.get("/tools/<slug>")
    def tool_page(slug):
        if slug not in tool_slugs():
            return not_found(None)
        return page(f"tools/{slug}.html")

    @app.get("/robots.txt")
    def robots():
        return Response(f"User-agent: *\nAllow: /\n\nSitemap: {request.url_root}sitemap.xml\n", mimetype="text/plain")

    @app.get("/sitemap.xml")
    def sitemap():
        root = request.url_root.rstrip("/")
        urls = ["/", "/about", "/privacy", "/contact"] + [f"/tools/{s}" for s in tool_slugs()]
        body = "".join(f"<url><loc>{root}{u}</loc></url>" for u in urls)
        return Response('<?xml version="1.0" encoding="UTF-8"?>'
                        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>',
                        mimetype="application/xml")

    @app.get("/manifest.webmanifest")
    def manifest():
        return send_from_directory(app.static_folder, "manifest.webmanifest", mimetype="application/manifest+json")

    # ---------------- errors
    def wants_json():
        return request.path.startswith("/api/")

    @app.errorhandler(ApiError)
    def on_api_error(e):
        return jsonify(error=e.message), e.status

    @app.errorhandler(404)
    def not_found(e):
        if wants_json():
            return jsonify(error="Not found."), 404
        resp = send_from_directory(PAGES, "404.html")
        resp.status_code = 404
        return resp

    @app.errorhandler(413)
    def too_big(e):
        return jsonify(error="That upload is too large."), 413

    @app.errorhandler(Exception)
    def on_error(e):
        if isinstance(e, HTTPException):
            if wants_json():
                return jsonify(error=e.description), e.code
            return e
        app.logger.exception("Unhandled error")
        if wants_json():
            return jsonify(error="Something went wrong on the server. Please try again."), 500
        return "Something went wrong.", 500

    return app


app = create_app()

if __name__ == "__main__":
    os.makedirs(Config.TMP_DIR, exist_ok=True)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG") == "1",
            threaded=True)
