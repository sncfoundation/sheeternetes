#!/usr/bin/env bash
# A docker CLI for tests: a container is a file in $FAKE_DOCKER_DIR holding its labels.
# Knows only the calls kubelet.sh makes.
set -euo pipefail
dir="${FAKE_DOCKER_DIR:?}"
cmd="$1"; shift
case "$cmd" in
  network) ;;
  run)
    name=''; labels=''
    while [ $# -gt 0 ]; do
      case "$1" in
        --name)  name="$2"; shift ;;
        --label) labels+="$2"$'\n'; shift ;;
      esac
      shift
    done
    printf '%s' "$labels" > "$dir/$name"
    echo "id-$name" ;;
  rm) rm -f "$dir/$2" ;;      # docker rm -f NAME
  ps)
    filter=''; format=''
    while [ $# -gt 0 ]; do
      case "$1" in
        --filter|-f) filter="$2"; shift ;;
        --format)    format="$2"; shift ;;
      esac
      shift
    done
    for f in "$dir"/*; do
      [ -e "$f" ] || continue
      n="$(basename "$f")"
      case "$filter" in
        label=*) grep -qxF "${filter#label=}" "$f" || continue ;;
        name=*)  [[ "$n" =~ ${filter#name=} ]] || continue ;;
      esac
      pod="$(sed -n 's/^sheeternetes.pod=//p' "$f")"
      case "$format" in
        '')                       echo "id-$n" ;;
        *'|{{.ID}}|{{.Ports}}|'*) echo "$pod|id-$n||$(sed -n 's/^sheeternetes.spec=//p' "$f")" ;;
        *'|{{.ID}}')              echo "$pod|id-$n" ;;
        *)                        echo "$pod" ;;
      esac
    done ;;
  *) echo "fake docker: unexpected command: $cmd $*" >&2; exit 1 ;;
esac
