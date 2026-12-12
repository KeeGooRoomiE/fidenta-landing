#!/usr/bin/env bash
set -euo pipefail

base=/opt/fidenta
install -d -m 0750 "$base/releases"
exec 9>"$base/deploy.lock"
flock -w 120 9

release=$(mktemp -d "$base/releases/release.XXXXXXXX")
trap 'rm -rf -- "$release"' EXIT
tar --extract --gzip --file=- --directory="$release" --no-same-owner --no-same-permissions

if [[ -f /etc/fidenta/site.env ]]; then
    set -a
    source /etc/fidenta/site.env
    set +a
fi

run_compose() {
    local directory=$1
    shift
    FIDENTA_RELEASE_TAG=${directory##*/} docker compose --project-name fidenta \
        --project-directory "$directory" -f "$directory/compose.yaml" "$@"
}

run_compose "$release" build
if ! run_compose "$release" up -d --no-build --wait --wait-timeout 90; then
    if [[ -L "$base/current" ]]; then
        run_compose "$(readlink "$base/current")" up -d --no-build --wait --wait-timeout 90
    fi
    exit 1
fi
ln -sfn "$release" "$base/current"
trap - EXIT
