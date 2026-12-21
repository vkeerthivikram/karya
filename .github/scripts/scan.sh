#!/usr/bin/env bash
set -euo pipefail

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Verify release binaries before running them, including in the production job.
download() {
  curl -fsSL --retry 3 "https://github.com/$1" -o "$work/archive"
  echo "$2  $work/archive" | sha256sum --check
  tar -xzf "$work/archive" -C "$work" "$3"
}

if [[ $1 == secrets ]]; then
  download gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz \
    551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb gitleaks
  "$work/gitleaks" git --redact=100 --log-opts=HEAD --no-banner .
  exit 0
fi

download aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz \
  c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6 trivy
case "$1" in
  infra) args=(config infra) ;;
  image) args=(image --image-src docker --scanners vuln "$2") ;;
  *) exit 2 ;;
esac

# Show all findings, then apply the threshold to that same report.
"$work/trivy" "${args[@]}" --format json --output "$work/report.json"
"$work/trivy" convert --format table --table-mode detailed "$work/report.json"
"$work/trivy" convert --format table --table-mode detailed --severity HIGH,CRITICAL --exit-code 1 "$work/report.json" >/dev/null
