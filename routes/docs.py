"""API documentation: OpenAPI spec at /api/openapi.json, Swagger UI at /docs."""

from flask import Blueprint, jsonify

from .openapi_spec import build_spec

bp = Blueprint("docs", __name__)

_SWAGGER_UI = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>API Docs — FrameGen Studio</title>
  <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">
  <style>body { margin: 0; }</style>
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    SwaggerUIBundle({
      url: "/api/openapi.json",
      dom_id: "#swagger-ui",
      deepLinking: true,
      defaultModelsExpandDepth: -1,
      docExpansion: "list",
    });
  </script>
</body>
</html>
"""


@bp.route("/docs")
def swagger_ui():
    return _SWAGGER_UI


@bp.route("/api/openapi.json")
def openapi_json():
    return jsonify(build_spec())
