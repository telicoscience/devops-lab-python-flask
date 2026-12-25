from hmac import compare_digest

from flask import Flask, request
from flask_restful import Api

from .app import User, Users, OlaMundo
from .db import init_db


def create_app(config):
    app = Flask(__name__)
    app.config.from_object(config)
    api = Api(app)
    hosted = app.config.get("HOSTED", False)
    configured = bool(app.config.get("MONGODB_SETTINGS"))
    if configured:
        init_db(app)

    @app.before_request
    def protect_hosted_records():
        if not hosted or request.endpoint not in {"user", "users"}:
            return
        token = app.config.get("LAB_API_TOKEN")
        if not configured or not token:
            return {"message": "Record API is not configured."}, 503
        supplied = request.headers.get("Authorization", "")
        if not compare_digest(supplied.encode(), f"Bearer {token}".encode()):
            return {"message": "Unauthorized"}, 401

    api.add_resource(Users, '/users')
    api.add_resource(OlaMundo, '/')
    api.add_resource(User, '/user', '/user/<string:cpf>')

    return app
