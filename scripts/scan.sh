#!/usr/bin/env bash
set -euo pipefail
script_dir=$(cd "$(dirname "$0")" && pwd)
cd "${EVIDENCE_DIR:?}"
sha256sum -c SHA256SUMS
curl --retry 3 -fsSL 'https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz' -o scanner.tgz
echo 'c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6  scanner.tgz' | sha256sum -c -
tar -xzf scanner.tgz trivy
./trivy image --input image.tar --format cyclonedx --output sbom.cdx.json
./trivy image --input image.tar --scanners vuln --ignore-unfixed --severity HIGH,CRITICAL --format json --output findings.json
python "$script_dir/image_evidence.py"
