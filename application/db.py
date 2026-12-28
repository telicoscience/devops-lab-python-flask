from mongoengine import connect


def create_connections(config):
    return connect(**config["MONGODB_SETTINGS"])
