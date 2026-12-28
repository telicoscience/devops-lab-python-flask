"""Bind the scanner's config digest to the one-image Docker archive."""
import hashlib
import json
from pathlib import Path
import tarfile


def confirm_identity(archive, metadata):
    with tarfile.open(archive) as bundle:
        manifest, = json.load(bundle.extractfile("manifest.json"))
        config = bundle.extractfile(manifest["Config"]).read()
    config_id = "sha256:" + hashlib.sha256(config).hexdigest()
    observed = metadata.get("ImageID", "")
    print("Archive config:", config_id, "Trivy:", observed)
    if observed.removeprefix("sha256:") != config_id[7:]:
        raise ValueError("Scanner and Docker archive configuration differ")
    return config_id


def summarize(folder):
    folder = Path(folder)
    report = json.loads((folder / "findings.json").read_text())
    if not report.get("Metadata") or not report.get("Results"):
        raise ValueError("Incomplete scan")
    config = confirm_identity(folder / "image.tar", report["Metadata"])
    items = [v for r in report["Results"]
             for v in r.get("Vulnerabilities", [])]
    return {
        "image": (folder / "image.id").read_text().strip(),
        "config_digest": config,
        "archive": (folder / "SHA256SUMS").read_text().split()[0],
        "findings": [{k: v.get(k) for k in (
            "VulnerabilityID", "PkgName", "Severity", "FixedVersion")}
            for v in items],
    }


if __name__ == "__main__":
    import os
    result = summarize(".")
    result["revision"] = os.environ["GITHUB_SHA"]
    Path("summary.json").write_text(json.dumps(result))
    print("scan", result["image"], "fixable_high_critical",
          len(result["findings"]))
    if result["findings"] and os.environ["GITHUB_EVENT_NAME"] not in (
            "push", "pull_request"):
        raise SystemExit("Publication blocked by scan policy")
