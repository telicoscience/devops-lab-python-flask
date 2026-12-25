from hmac import compare_digest
from threading import Lock

from flask import Flask, request
from flask_mongoengine.connection import create_connections
from flask_mongoengine.json import override_json_encoder
from flask_restful import Api
from mongoengine.connection import ConnectionFailure
from pymongo.errors import PyMongoError

from .app import User, Users, OlaMundo
from .db import init_db


def create_app(config):
    app = Flask(__name__)
    app.config.from_object(config)
    api = Api(app)
    hosted = app.config.get("HOSTED", False)
    configured = bool(app.config.get("MONGODB_SETTINGS"))
    connection_lock = Lock()
    if hosted:
        override_json_encoder(app)
    else:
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

        # SRV resolution can fail before a client even exists. Only resolve
        # after authorization, and allow a later request to retry setup.
        try:
            with connection_lock:
                if 'lab_db' not in app.extensions:
                    app.extensions['lab_db'] = create_connections(app.config)
            app.extensions['lab_db'].admin.command('ping')
        except (PyMongoError, ConnectionFailure, ValueError) as exc:
            app.logger.warning('MongoDB unavailable (%s)', type(exc).__name__)
            return {"message": "Database unavailable."}, 503

    api.add_resource(Users, '/users')
    api.add_resource(OlaMundo, '/')
    api.add_resource(User, '/user', '/user/<string:cpf>')

    return app
