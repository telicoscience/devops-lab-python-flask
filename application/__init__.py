from hmac import compare_digest
from threading import Lock
from urllib.parse import urlsplit

from flask import Flask, g, request
from flask_restful import Api
from mongoengine.connection import ConnectionFailure, get_connection
from pymongo.errors import PyMongoError

from .app import CreateUser, LookupUser, Users, OlaMundo
from .db import create_connections
from . import admin, demo, metrics, public
from .monitors import register
from .telemetry import setup


def create_app(config):
    app = Flask(__name__)
    setup(app)
    app.config.from_object(config)
    app.debug = False
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
    tokens = {owner: app.config.get(key) for owner, key in (
        ("primary", "LAB_API_TOKEN"), ("secondary", "LAB_SECONDARY_TOKEN"))}
    if tokens["secondary"] and (not tokens["primary"] or
                                tokens["primary"] == tokens["secondary"]):
        raise ValueError("Separate owner credentials are required")
    if any(t and (not t.isascii() or any(c.isspace() for c in t))
           for t in tokens.values()):
        raise ValueError("Invalid owner credential format")
    api = Api(app)
    hosted = app.config.get("HOSTED", False)
    configured = bool(app.config.get("MONGODB_SETTINGS"))
    if app.config.get("REQUIRE_RECORDS") and (
            not configured or not tokens["primary"]):
        raise ValueError("Missing record service configuration")
    if app.config.get("REQUIRE_RECORDS"):
        uri = urlsplit(app.config["MONGODB_SETTINGS"].get("host", ""))
        if (uri.scheme not in {"mongodb", "mongodb+srv"} or not uri.hostname
                or not uri.path.strip("/") or not uri.username
                or not uri.password):
            raise ValueError("Invalid record database configuration")
    connection_lock = Lock()
    if not hosted:
        create_connections(app.config)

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
    def protect_records():
        if request.endpoint not in {"user", "users", "lookup"}:
            return
        if not configured or not tokens["primary"]:
            return {"message": "Record API is not configured."}, 503
        supplied = request.headers.get("Authorization", "")
        g.owner = next((owner for owner, token in tokens.items()
                        if token and compare_digest(
                            supplied.encode(), f"Bearer {token}".encode())),
                       None)
        if g.owner is None:
            return {"message": "Unauthorized"}, 401

        # SRV resolution can fail before a client even exists. Only resolve
        # after authorization, and allow a later request to retry setup.
        try:
            ping_database()
        except (PyMongoError, ConnectionFailure, ValueError) as exc:
            g.failure_class = type(exc).__name__
            return {"message": "Database unavailable."}, 503

    @app.after_request
    def prevent_record_caching(response):
        if request.path == "/":
            response.vary.add("Accept")
            response.headers["Cache-Control"] = "no-store"
        if request.endpoint in {"user", "users", "lookup",
                                "health_live", "health_ready"}:
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.route('/health/live', methods=['GET'])
    def health_live():
        return {"status": "ok"}, 200

    @app.route('/health/ready', methods=['GET'])
    def health_ready():
        try:
            ping_database()
        except (PyMongoError, ConnectionFailure, ValueError) as exc:
            g.failure_class = type(exc).__name__
            return {"status": "unavailable"}, 503
        return {"status": "ready"}, 200

    api.add_resource(Users, '/users')
    api.add_resource(OlaMundo, '/')
    api.add_resource(CreateUser, "/user", endpoint="user")
    api.add_resource(LookupUser, "/user/lookup", endpoint="lookup")

    register(app, ping_database)
    admin.register(app)
    public.register(app, ping_database)
    demo.register(app)
    metrics.register(app, ping_database)
    return app
