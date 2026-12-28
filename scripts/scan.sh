#!/usr/bin/env bash
set -euo pipefail
cd "${EVIDENCE_DIR:?}"
sha256sum -c SHA256SUMS
curl --retry 3 -fsSL 'https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz' -o scanner.tgz
echo 'c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6  scanner.tgz' | sha256sum -c -
tar -xzf scanner.tgz trivy
./trivy image --input image.tar --format cyclonedx --output sbom.cdx.json
./trivy image --input image.tar --scanners vuln --ignore-unfixed --severity HIGH,CRITICAL --format json --output findings.json
python - <<'PY'
import json, os, pathlib
report = json.load(open('findings.json'))
if not report.get("Metadata") or not report.get("Results"):
    raise SystemExit("Incomplete scan")
image = pathlib.Path('image.id').read_text().strip()
if report["Metadata"].get("ImageID") != image:
    raise SystemExit("Scan did not identify the tested image")
items = [v for r in report["Results"] for v in r.get("Vulnerabilities", [])]
result = dict(revision=os.environ["GITHUB_SHA"], image=image,
              archive=open("SHA256SUMS").read().split()[0],
              findings=[{k: v.get(k) for k in ("VulnerabilityID", "PkgName",
                        "Severity", "FixedVersion")} for v in items])
json.dump(result, open("summary.json", "w"))
print("scan", image, "fixable_high_critical", len(items))
if items and os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch":
    raise SystemExit("Publication blocked by scan policy")
PY
