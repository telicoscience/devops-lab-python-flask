import pytest
from mongoengine import disconnect
from mongomock import MongoClient

from application import create_app


class MockConfig:
    TESTING = True
    MONGODB_SETTINGS = {
        "db": "pulseops_test",
        "mongo_client_class": MongoClient,
        "uuidRepresentation": "standard",
    }


@pytest.fixture(autouse=True)
def isolated_database():
    disconnect()
    yield
    disconnect()


@pytest.fixture
def client():
    return create_app(MockConfig).test_client()


def pytest_addoption(parser):
    parser.addoption("--reverse", action="store_true", help="Reverse order")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--reverse"):
        items.reverse()
