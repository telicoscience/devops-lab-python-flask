import os
from urllib.parse import quote_plus

from mongomock import MongoClient


class DevConfig:

    MONGODB_SETTINGS = {
        'db': os.getenv('MONGODB_DB'),
        'host': os.getenv('MONGODB_HOST'),
        'username': os.getenv('MONGODB_USERNAME'),
        'password': os.getenv('MONGODB_PASSWORD')
    }


def hosted_database():
    uri = os.getenv('MONGODB_URI')
    if not uri:
        user = os.getenv('MONGODB_USER')
        password = os.getenv('MONGODB_PASSWORD')
        host = os.getenv('MONGODB_HOST')
        database = os.getenv('MONGODB_DB')
        if not all((user, password, host, database)):
            return None
        uri = (f'mongodb+srv://{quote_plus(user)}:{quote_plus(password)}'
               f'@{host}/{database}?retryWrites=true&w=majority')
    return {'host': uri, 'serverSelectionTimeoutMS': 5000}


class ProdConfig:
    DEBUG = False
    HOSTED = True
    LAB_API_TOKEN = os.getenv('LAB_API_TOKEN')
    MONGODB_SETTINGS = hosted_database()


class MockConfig:

    MONGODB_SETTINGS = {
        'db': 'users',
        'host': 'localhost',  # Host padrão
        'port': 27017,  # Porta padrão
        'mongo_client_class': MongoClient  # Usando mongomock.MongoClient

    }
