#!/usr/bin/env bash
#
# Build the static site: the browser labs and the handbook, into one directory.
# The same command builds GitHub Pages (.github/workflows/pages.yml) and the
# serving image of the Cozystack catalog (deploy/Containerfile.web), so the two
# cannot diverge.
#
#   tools/build-web.sh [destination-directory]     (default: _site)
#
# One source for every file:
#   web/labs/**             the lab pages, the lab definitions and the simulator
#   Code.gs and the other .gs files, hack/{sheet-mock,gas-fakes,formula-port}.js
#                           the control plane the labs run, copied as they are
#   README.md, docs/*.md    the handbook, rendered by tools/build-handbook.py
set -euo pipefail
cd "$(dirname "$0")/.."
out=${1:-_site}
rm -rf "$out"
mkdir -p "$out/labs/src/hack"

cp web/index.html web/logo.svg "$out/"
cp web/labs/*.html web/labs/*.js web/labs/*.css "$out/labs/"
cp Code.gs Runtime.gs Selftest.gs Sheetstor.gs "$out/labs/src/"
cp hack/sheet-mock.js hack/gas-fakes.js hack/formula-port.js "$out/labs/src/hack/"
python3 tools/build-handbook.py "$out"

# Required contents; an empty file counts as missing.
need="index.html logo.svg labs/index.html labs/ui.js labs/sim.js labs/labs.js labs/loader.js labs/style.css
      labs/src/Code.gs labs/src/Runtime.gs labs/src/Selftest.gs labs/src/Sheetstor.gs
      labs/src/hack/sheet-mock.js labs/src/hack/gas-fakes.js labs/src/hack/formula-port.js
      handbook/index.html handbook/introduction.html handbook/the-scheduler-is-a-formula.html
      handbook/install-in-cozystack.html ru/handbook/index.html"
miss=0
for f in $need; do
  if [ -s "$out/$f" ]; then printf '  ok %s\n' "$f"; else printf '  MISSING or empty: %s\n' "$f"; miss=1; fi
done
[ "$miss" = 0 ] || { echo "site incomplete"; exit 1; }

# Local links must lead somewhere.
python3 - "$out" <<'PY'
import os, re, sys, urllib.parse
root = sys.argv[1]
ref = re.compile(r'(?:href|src)\s*=\s*["\']([^"\']+)["\']', re.I)
bad = []
for dirpath, _, files in os.walk(root):
    for name in files:
        if not name.endswith('.html'):
            continue
        path = os.path.join(dirpath, name)
        text = open(path, encoding='utf-8', errors='replace').read()
        for raw in ref.findall(text):
            if re.match(r'^(https?:|mailto:|data:|#|//|\?)', raw):
                continue
            target = urllib.parse.unquote(raw.split('#')[0].split('?')[0])
            if not target:
                continue
            base = root if target.startswith('/') else dirpath
            dest = os.path.normpath(os.path.join(base, target.lstrip('/')))
            if os.path.isdir(dest):
                dest = os.path.join(dest, 'index.html')
            if not os.path.exists(dest):
                bad.append(f"{os.path.relpath(path, root)} -> {raw}")
if bad:
    print("  broken local links:"); [print("    " + b) for b in bad]; sys.exit(1)
print("  ok local links")
PY
echo "  site built in $out/ ($(find "$out" -type f | wc -l | tr -d ' ') files)"
