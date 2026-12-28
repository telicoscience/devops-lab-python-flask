from uuid import uuid4

import mongoengine as db


class UserModel(db.Document):
    # Legacy records have no verified owner. Keep that collection untouched.
    meta = {"collection": "owned_lab_records",
            "indexes": [{"fields": ["owner", "cpf"], "unique": True}]}

    public_id = db.StringField(required=True, unique=True,
                               default=lambda: uuid4().hex)
    owner = db.StringField(required=True)
    cpf = db.StringField(required=True)
    first_name = db.StringField(required=True)
    last_name = db.StringField(required=True)
    email = db.EmailField(required=True)
    birth_date = db.DateTimeField(required=True)
