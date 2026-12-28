import pytest
import yaml

from application import create_app
from conftest import MockConfig


def test_release_requires_green_ci():
    with open(".github/workflows/ci.yml") as stream:
        jobs = yaml.load(stream, Loader=yaml.BaseLoader)["jobs"]
    assert jobs["integration"]["needs"] == "test"
    assert "scripts/integration.sh" in str(jobs["integration"])


def test_duplicate_owner_tokens_rejected():
    class BadConfig(MockConfig):
        LAB_SECONDARY_TOKEN = MockConfig.LAB_API_TOKEN

    with pytest.raises(ValueError, match="Separate owner"):
        create_app(BadConfig)


def test_strict_startup():
    class BadConfig(MockConfig):
        REQUIRE_RECORDS = True
        LAB_API_TOKEN = None
        LAB_SECONDARY_TOKEN = None

    with pytest.raises(ValueError, match="Missing record"):
        create_app(BadConfig)


def test_aws_verification_also_checks_the_image():
    with open(".github/workflows/main.yml") as stream:
        jobs = yaml.load(stream, Loader=yaml.BaseLoader)["jobs"]
    assert "scripts/integration.sh" in str(jobs["verify"])
    assert "id-token" not in str(jobs["verify"])


def test_invalid_database_configuration():
    class MissingDatabase(MockConfig):
        REQUIRE_RECORDS = True
        MONGODB_SETTINGS = {"host": "mongodb://app:synthetic@mongodb/"}

    with pytest.raises(ValueError, match="Invalid record database") as error:
        create_app(MissingDatabase)
    assert "synthetic" not in str(error.value)
