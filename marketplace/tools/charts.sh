#!/usr/bin/env bash
# Package the application charts for clusters without Cozystack (INSTALL.md).
#
#   charts.sh <release tag> <output directory>
#
# Run on the tree of a release after pin-images.py, so the charts name the images
# of that release by tag and digest. Helm needs a three-part version, and the
# releases of Sheeternetes have six parts: v0.0.0.0.0.N is published as chart
# version 0.0.N. The workbench is left out: it orders its parts as artifacts of a
# connected catalog, which only Cozystack has.
set -euo pipefail
tag=${1:?usage: charts.sh <release tag> <output directory>}
out=${2:?usage: charts.sh <release tag> <output directory>}
[[ $tag =~ ^v0\.0\.0\.0\.0\.([0-9]+)$ ]] || { echo "charts.sh: $tag is not a release tag (v0.0.0.0.0.N)" >&2; exit 1; }
version="0.0.${BASH_REMATCH[1]}"
apps="$(cd "$(dirname "$0")/.." && pwd)/repos/sheeternetes/packages/apps"
mkdir -p "$out"
for chart in sheeternetes sheeternetes-calc sheeternetes-lab sheeternetes-handbook; do
  helm package "$apps/$chart" --version "$version" --app-version "$tag" --destination "$out" >/dev/null
  echo "$out/$chart-$version.tgz"
done
