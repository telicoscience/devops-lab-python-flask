"""Exercise only the ephemeral loopback server launched by CI."""
import json
import os
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

base = "http://127.0.0.1:" + str(int(os.environ["API_PORT"]))
token = os.environ["LAB_API_TOKEN"]


def check(path, expected, data=None, **headers):
    request = Request(base + path, headers=headers)
    if data:
        request.data = json.dumps(data).encode()
        request.add_header("Content-Type", "application/json")
    try:
        response = urlopen(request, timeout=8)
    except HTTPError as error:
        response = error
    with response:
        if response.status != expected:
            sys.exit(f"Unexpected HTTP {response.status} for {path}")
        print(path, "HTTP", response.status)
        return json.load(response)


auth = {"Authorization": "Bearer " + token}
check("/health/live", 200)
check("/health/ready", 200)
check("/users", 401)
if sys.argv[1] == "write":
    record = dict(first_name="Synthetic", last_name="Fixture",
                  email="lab@example.test", birth_date="2000-02-29",
                  cpf="123.456.789-09")
    created = check("/user", 201, record, **auth)
    if not re.fullmatch("[0-9a-f]{32}", created["id"]):
        sys.exit("Invalid public ID")
    with open(sys.argv[2], "x") as stream:
        stream.write(created["id"])
else:
    with open(sys.argv[2]) as stream:
        key = stream.read()
    result = check("/user/lookup", 200, **auth, **{"X-Record-ID": key})
    if result != {"id": key}:
        sys.exit("Persistence mismatch")
    print("Persistence smoke OK")
