#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Drop inherited TF_* overrides, credentials and CLI configuration.
tf() { env -i PATH="$PATH" HOME="$work" CHECKPOINT_DISABLE=1 TF_IN_AUTOMATION=1 terraform "$@"; }
tf fmt -recursive -check infra/terraform
cp -R infra/terraform "$work/model"
cd "$work/model"
for root in modules/workload modules/scenario lab comparison; do
  (
    cd "$root"
    rm -rf .terraform
    tf init -backend=false -input=false -get=true -no-color
    tf validate -no-color
    tf test -no-color
  )
done
if find . -name '*.tfstate*' -o -name '*.tfplan' | grep .; then
  echo 'Unexpected persistent output' >&2
  exit 1
fi
