"""Send errors from /api/ addresses as JSON instead of HTML pages."""
import json

from flask import request
from werkzeug.exceptions import HTTPException


def handle_http_error(error):
    if not request.path.startswith("/api/"):
        return error  # ordinary pages keep the normal error page
    response = error.get_response()
    message = error.description
    if error.code == 500:  # never show what broke inside
        message = "Something went wrong on the server."
    response.data = json.dumps({"error": message})
    response.content_type = "application/json"
    return response


def init_app(app):
    app.register_error_handler(HTTPException, handle_http_error)
