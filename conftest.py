import pytest
from mongoengine import disconnect
from mongomock import MongoClient

from application import create_app


class MockConfig:
    TESTING = True
    LAB_API_TOKEN = "test-only"
    LAB_SECONDARY_TOKEN = "test-second"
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
    session = create_app(MockConfig).test_client()
    session.environ_base["HTTP_AUTHORIZATION"] = "Bearer test-only"
    return session


def pytest_addoption(parser):
    parser.addoption("--reverse", action="store_true", help="Reverse order")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--reverse"):
        items.reverse()
