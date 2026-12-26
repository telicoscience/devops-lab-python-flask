from hmac import compare_digest
from threading import Lock

from flask import Flask, request
from flask_mongoengine.connection import create_connections
from flask_mongoengine.json import override_json_encoder
from flask_restful import Api
from mongoengine.connection import ConnectionFailure, get_connection
from pymongo.errors import PyMongoError

from .app import User, Users, OlaMundo
from .db import init_db


def create_app(config):
    app = Flask(__name__)
    app.config.from_object(config)
    app.debug = bool(app.config.get("DEBUG", False))
    api = Api(app)
    hosted = app.config.get("HOSTED", False)
    configured = bool(app.config.get("MONGODB_SETTINGS"))
    connection_lock = Lock()
    if hosted:
        override_json_encoder(app)
    else:
        init_db(app)

    def ping_database():
        if hosted:
            if not configured:
                raise ConnectionFailure("Database is not configured.")
            with connection_lock:
                if 'lab_db' not in app.extensions:
                    app.extensions['lab_db'] = create_connections(app.config)
            app.extensions['lab_db'].admin.command('ping')
        else:
            get_connection().admin.command('ping')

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
            ping_database()
        except (PyMongoError, ConnectionFailure, ValueError) as exc:
            app.logger.warning('MongoDB unavailable (%s)', type(exc).__name__)
            return {"message": "Database unavailable."}, 503

    @app.route('/health/live', methods=['GET'])
    def health_live():
        return {"status": "ok"}, 200

    @app.route('/health/ready', methods=['GET'])
    def health_ready():
        try:
            ping_database()
        except (PyMongoError, ConnectionFailure, ValueError) as exc:
            app.logger.warning('Readiness check failed (%s)',
                               type(exc).__name__)
            return {"status": "unavailable"}, 503
        return {"status": "ready"}, 200

    api.add_resource(Users, '/users')
    api.add_resource(OlaMundo, '/')
    api.add_resource(User, '/user', '/user/<string:cpf>')

    return app
