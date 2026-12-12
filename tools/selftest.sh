#!/bin/sh
# Runs a packaged GLim.app's headless self-test and checks its log (the
# self-test always exits 0). Used by mac_release.sh and CI.
#
#   sh tools/selftest.sh dist/GLim.app
#
# It converts and builds one of GLim's own shaders (needs CMake and the Xcode
# tools, as for users), then starts Syphon, NDI and OSC and fetches GitHub's
# releases list (the update check's HTTPS, with the bundled certificates).
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
app=${1:?usage: selftest.sh path/to/GLim.app}
shader=$(ls "$repo"/original-shaders/*.fs | head -n 1)
check=$(mktemp -d)
"$app/Contents/MacOS/GLim" --selftest "$shader" "$check"
log="$check/selftest.log"
for want in "ok=True validated=True" "built " "sender Syphon: ok" "sender NDI: ok" "osc: ok" "updates: ok"; do
	grep -q "$want" "$log" 2>/dev/null ||
		{ echo "Self-test failed (no \"$want\"):" >&2; cat "$log" >&2; exit 1; }
done
! grep -q Traceback "$log" || { echo "Self-test failed:" >&2; cat "$log" >&2; exit 1; }
rm -rf "$check"
echo "Self-test OK"
