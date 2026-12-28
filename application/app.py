import re
from datetime import date

from flask import jsonify, request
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


def serialize(user):
    return {
        "_id": {"$oid": str(user.id)},
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "cpf": user.cpf,
        "birth_date": {"$date": user.birth_date.isoformat() + "Z"},
    }


class Users(Resource):
    def get(self):
        return jsonify([serialize(user) for user in UserModel.objects()])


class OlaMundo(Resource):
    def get(self):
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
            user = UserModel(**data).save()
        except (ValidationError, ValueError):
            return {"message": "Invalid record fields."}, 400
        except NotUniqueError:
            return {"message": "CPF already exists in database!"}, 409
        return {"id": str(user.id), "message": "User created."}, 201


class LookupUser(Resource):
    def get(self, cpf):
        if not validate_cpf(cpf):
            return {"message": "CPF is invalid!"}, 400
        user = UserModel.objects(cpf=cpf).first()
        if user is None:
            return {"message": "User does not exist in database!"}, 404
        return jsonify([serialize(user)])
