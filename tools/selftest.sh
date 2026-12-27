#!/bin/sh
# Runs a packaged GLim.app's headless self-test and checks its log (the
# self-test always exits 0). Used by mac_release.sh and CI.
#
#   sh tools/selftest.sh dist/GLim.app [arm64|x86_64]
#
# The second argument runs one CPU type's code of the universal app (x86_64 on
# Apple silicon goes through Rosetta).
#
# It converts and builds one of GLim's own shaders (needs CMake and the Xcode
# tools, as for users), then starts Syphon and OSC and fetches GitHub's
# releases list (the update check's HTTPS, with the bundled certificates).
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
app=${1:?usage: selftest.sh path/to/GLim.app [arm64|x86_64]}
arch=${2:-}
shader=$(ls "$repo"/original-shaders/*.fs | head -n 1)
check=$(mktemp -d)
# At most 10 minutes (the plugin build takes one or two), so a hang fails
# instead of stalling the release or CI
if [ -n "$arch" ]; then
	arch "-$arch" "$app/Contents/MacOS/GLim" --selftest "$shader" "$check" &
else
	"$app/Contents/MacOS/GLim" --selftest "$shader" "$check" &
fi
pid=$!
sleep 600 </dev/null >/dev/null 2>&1 &
timer=$!
while kill -0 "$pid" 2>/dev/null; do
	if ! kill -0 "$timer" 2>/dev/null; then
		kill "$pid"; echo "Self-test timed out after 10 minutes" >&2; break
	fi
	sleep 1
done
kill "$timer" 2>/dev/null || true
wait "$timer" 2>/dev/null || true
wait "$pid" 2>/dev/null || true
log="$check/selftest.log"
# GitHub's CI machines share addresses and often run out of anonymous API
# requests; a reply from GitHub still shows that HTTPS and the certificates work.
if grep -q "updates: HTTP Error 403: rate limit exceeded" "$log" 2>/dev/null; then
	echo "(update check: GitHub's rate limit, but HTTPS works)"
	updates="updates: HTTP Error 403"
else
	updates="updates: ok"
fi
for want in "ok=True validated=True" "built " "sender Syphon: ok" "osc: ok" "midi: ok" "audio: ok" "link: ok" "notap: ok" "$updates"; do
	grep -q "$want" "$log" 2>/dev/null ||
		{ echo "Self-test failed (no \"$want\"):" >&2; cat "$log" >&2; exit 1; }
done
! grep -q Traceback "$log" || { echo "Self-test failed:" >&2; cat "$log" >&2; exit 1; }
rm -rf "$check"
echo "Self-test OK${arch:+ ($arch)}"
