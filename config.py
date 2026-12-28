import os
from urllib.parse import quote_plus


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
    return {'host': uri, 'serverSelectionTimeoutMS': 2500,
            'connectTimeoutMS': 2000, 'timeoutMS': 3000}


class ProdConfig:
    OPERATOR_HASH = os.getenv("PULSEOPS_OPERATOR_HASH")
    MONITOR_READ_TOKEN = os.getenv("PULSEOPS_READ_TOKEN")
    METRICS_TOKEN = os.getenv("PULSEOPS_METRICS_TOKEN")
    METRICS_DIR = os.getenv("PULSEOPS_METRICS_DIR")
    TARGET_KEYS = set(filter(None, os.getenv(
        "PULSEOPS_TARGET_KEYS", "").split(",")))
    DISABLE_CONSOLE = os.getenv("PULSEOPS_DISABLE_CONSOLE") == "1"
    DISABLE_DEMO = os.getenv("PULSEOPS_DISABLE_DEMO") == "1"
    DEBUG = False
    HOSTED = True
    LAB_API_TOKEN = os.getenv('LAB_API_TOKEN')
    LAB_SECONDARY_TOKEN = os.getenv("LAB_SECONDARY_TOKEN")
    MONGODB_SETTINGS = hosted_database()
    REQUIRE_RECORDS = os.getenv("PULSEOPS_REQUIRE_RECORDS") == "1"


class PreviewConfig:
    HOSTED = True
    DEBUG = False
    DISABLE_CONSOLE = True
    DISABLE_DEMO = False
    METRICS_TOKEN = None
    LAB_API_TOKEN = None
    MONGODB_SETTINGS = None
