from pathlib import Path

import pytest
import yaml

from scripts.render_task import check_service, render

ROLE = "arn:aws:iam::123456789012:role/"
SECRET = "arn:aws:secretsmanager:us-east-1:123456789012:secret:"
ENV = dict(CONTAINER_NAME="web", AWS_REGION="us-east-1", GITHUB_SHA="a"*40,
           EXECUTION_ROLE_ARN=ROLE+"pull", TASK_ROLE_ARN=ROLE+"app",
           TOKEN_SECRET_ARN=SECRET+"lab", MONGO_SECRET_ARN=SECRET+"db")
IMAGE = "123456789012.dkr.ecr.us-east-1.amazonaws.com/demo@sha256:" + "b"*64


def test_offline_render():
    task = render(IMAGE, ENV)
    web = task["containerDefinitions"][0]
    assert web["image"] == IMAGE
    assert web["secrets"][0]["valueFrom"] == SECRET + "db"
    assert web["portMappings"][0]["containerPort"] == 5000
    docker = Path("Dockerfile").read_text()
    assert "EXPOSE 5000" in docker and "0.0.0.0:5000" in docker
    compose = yaml.safe_load(Path("docker-compose.yml").read_text())
    assert compose["services"]["api"]["ports"][0].endswith(":5000")
    check_service([dict(containerName="web", containerPort=5000)])
    with pytest.raises(ValueError):
        render(IMAGE, ENV | {"CONTAINER_NAME": "wrong"})
    with pytest.raises(ValueError):
        render("repo:latest", ENV)
    with pytest.raises(ValueError):
        check_service([dict(containerName="web", containerPort=3000)])


def test_no_publish_on_failed_verification():
    workflow = Path(".github/workflows/main.yml").read_text()
    jobs = yaml.load(workflow, Loader=yaml.BaseLoader)["jobs"]
    verify = jobs["verify"]
    deploy = jobs["deploy"]
    steps = [s.get("run") for s in verify["steps"]]
    assert steps.index("make test") < steps.index("bash scripts/scan.sh")
    assert not any(s.get("continue-on-error") for s in verify["steps"])
    assert deploy["needs"] == "verify" and "always()" not in deploy["if"]
    assert "docker build" not in str(deploy) and ":latest" not in str(deploy)
    assert "docker load" in str(deploy) and "sha256sum -c" in str(deploy)


def test_scanner_failure_aborts(tmp_path):
    import hashlib
    import os
    import subprocess

    # Stub only the download. No network or AWS operations in this test.
    blob = b"fixture"
    (tmp_path / "image.tar").write_bytes(blob)
    (tmp_path / "SHA256SUMS").write_text(
        hashlib.sha256(blob).hexdigest() + "  image.tar\n")
    stub = tmp_path / "curl"
    stub.write_text("#!/bin/sh\nexit 42\n")
    stub.chmod(0o700)
    env = dict(os.environ, EVIDENCE_DIR=str(tmp_path),
               PATH=str(tmp_path) + ":" + os.environ["PATH"])
    result = subprocess.run(["bash", "scripts/scan.sh"], env=env)
    assert result.returncode == 42
    assert not (tmp_path / "summary.json").exists()


def test_scanner_config_matches_archive(tmp_path):
    import hashlib
    import tarfile
    from scripts.image_evidence import confirm_identity

    config = b'{"architecture":"amd64"}'
    (tmp_path / "config.json").write_bytes(config)
    (tmp_path / "manifest.json").write_text('[{"Config":"config.json"}]')
    archive = tmp_path / "image.tar"
    with tarfile.open(archive, "w") as bundle:
        for name in ("config.json", "manifest.json"):
            bundle.add(tmp_path / name, arcname=name)
    key = "sha256:" + hashlib.sha256(config).hexdigest()
    assert confirm_identity(archive, {"ImageID": key}) == key
    with pytest.raises(ValueError):
        confirm_identity(archive, {"ImageID": "sha256:" + "a"*64})
