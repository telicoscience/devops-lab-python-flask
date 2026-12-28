"""Render with secret references only. No AWS credentials needed."""
import json
import os
from pathlib import Path
import re
import sys


def check_service(mappings):
    if not mappings or any(item["containerName"] != "web" or
                           item["containerPort"] != 5000 for item in mappings):
        raise ValueError("Require a web:5000 service mapping")


def render(image, env):
    task = json.loads(Path("ecs-taskdef.json").read_text())
    container, = task["containerDefinitions"]
    command = container["healthCheck"]["command"][-1]
    if (container["name"] != "web" or env["CONTAINER_NAME"] != "web"
            or container["portMappings"][0]["containerPort"] != 5000
            or ":5000/health/live" not in command
            or not re.fullmatch(r"[\w./-]+@sha256:[a-f0-9]{64}", image)
            or not re.fullmatch("[a-f0-9]{40}", env["GITHUB_SHA"])):
        raise ValueError("Invalid web release contract")
    for role in ("executionRoleArn", "taskRoleArn"):
        arn = env[task[role]]
        if not re.fullmatch(r"arn:aws:iam::\d{12}:role/[\w+=,.@/-]+", arn):
            raise ValueError("Expected IAM role ARN")
        task[role] = arn
    if task["executionRoleArn"] == task["taskRoleArn"]:
        raise ValueError("Separate ECS roles required")
    container["image"] = image
    for secret in container["secrets"]:
        arn = env[secret["valueFrom"]]
        if not arn.startswith("arn:aws:secretsmanager:" + env["AWS_REGION"]
                              + ":") or ":secret:" not in arn:
            raise ValueError("Expected regional secret ARN")
        secret["valueFrom"] = arn
    container["environment"][1]["value"] = env["GITHUB_SHA"]
    options = container["logConfiguration"]["options"]
    options["awslogs-region"] = env["AWS_REGION"]
    return task


if __name__ == "__main__":
    if sys.argv[1] == "--check-service":
        check_service(json.loads(Path(sys.argv[2]).read_text()))
    else:
        print(json.dumps(render(sys.argv[1], os.environ)))
