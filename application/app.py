import re
from datetime import date

from flask import (
    current_app, g, jsonify, make_response, render_template, request
)
from flask_restful import Resource
from mongoengine import NotUniqueError, ValidationError

from .model import UserModel

FIELDS = {"first_name", "last_name", "email", "cpf", "birth_date"}


def validate_cpf(cpf):
    if not re.fullmatch(r'[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}', cpf):
        return False
    digits = [int(c) for c in cpf if c.isdigit()]
    if len(set(digits)) == 1:
        return False
    for length in (9, 10):
        total = sum(d * (length + 1 - i)
                    for i, d in enumerate(digits[:length]))
        if (total * 10 % 11) % 10 != digits[length]:
            return False
    return True


class Users(Resource):
    def get(self):
        records = UserModel.objects(owner=g.owner).only("public_id")
        return jsonify([{"id": user.public_id} for user in records])


class OlaMundo(Resource):
    def get(self):
        accepts = request.accept_mimetypes
        types = ["application/json", "text/html"]
        if accepts.best_match(types) == "text/html":
            return make_response(
                render_template(
                    "home.html",
                    demo_enabled=not current_app.config.get("DISABLE_DEMO"),
                    admin_enabled=bool(
                        current_app.config.get("OPERATOR_HASH")
                        and not current_app.config.get("DISABLE_CONSOLE")
                    ),
                )
            )
        return 'Olá mundo'


class CreateUser(Resource):
    def post(self):
        data = request.get_json(silent=True)
        if (not isinstance(data, dict) or set(data) != FIELDS
                or any(not isinstance(v, str) or not v.strip()
                       for v in data.values())):
            return {"message": "Invalid record fields."}, 400
        if not validate_cpf(data["cpf"]):
            return {"message": "CPF is invalid!"}, 400
        try:
            birthday = date.fromisoformat(data["birth_date"])
            if birthday.isoformat() != data["birth_date"]:
                raise ValueError
            user = UserModel(owner=g.owner, **data).save()
        except (ValidationError, ValueError):
            return {"message": "Invalid record fields."}, 400
        except NotUniqueError:
            return {"message": "CPF already exists in database!"}, 409
        return {"id": user.public_id}, 201


class LookupUser(Resource):
    def get(self):
        key = request.headers.get("X-Record-ID", "")
        if not re.fullmatch("[0-9a-f]{32}", key):
            return {"message": "Invalid record ID."}, 400
        record = UserModel.objects(
            owner=g.owner, public_id=key).only("public_id").first()
        if record is None:
            return {"message": "Record not found."}, 404
        return jsonify({"id": record.public_id})
