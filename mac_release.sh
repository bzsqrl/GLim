#!/bin/sh
# Builds a signed, notarized GLim.app (Apple silicon, macOS 14+) and packages
# it for release as _release/GLim-<version>-macos.zip: a GLim-<version> folder
# with the app and the package files compile.py writes (license, notices,
# manual, original shaders, TouchOSC layouts).
#   sh mac_release.sh
# Run from anywhere; uses venv (or $GLIM_PYTHON), set up as in README.md.
# Signing uses the keychain's Developer ID Application certificate
# (GLIM_SIGN_IDENTITY picks one if there are several), so no name or team ID is
# kept in the repository. Notarizing uses the keychain profile made by
# `xcrun notarytool store-credentials` (whorld-notary unless GLIM_NOTARY_PROFILE
# says otherwise). GLIM_NOTARIZE=0 signs without notarizing.
set -eu
repo=$(cd "$(dirname "$0")" && pwd)
cd "$repo"
python=${GLIM_PYTHON:-$repo/venv/bin/python}

identity=${GLIM_SIGN_IDENTITY:-$(security find-identity -v -p codesigning |
	sed -n 's/.*"\(Developer ID Application: .*\)"$/\1/p' | head -n 1)}
[ -n "$identity" ] || { echo "No Developer ID Application certificate in the keychain" >&2; exit 1; }
echo "Signing with $identity"

# PyInstaller signs every binary it collects; compile.py then fixes
# Syphon.framework's layout and signs it and the app
GLIM_SIGN_IDENTITY="$identity" "$python" compile.py
app="$repo/dist/GLim.app"
version=$(/usr/libexec/PlistBuddy -c "Print CFBundleVersion" "$app/Contents/Info.plist")

# No binary may need a newer macOS than the app says it runs on
min_os=$(/usr/libexec/PlistBuddy -c "Print LSMinimumSystemVersion" "$app/Contents/Info.plist")
too_new=$(find "$app" -type f | while read -r f; do
	file -b "$f" | grep -q '^Mach-O' || continue
	for minos in $(otool -l "$f" | awk '/minos/{print $2} /LC_VERSION_MIN_MACOSX/{getline; getline; print $2}'); do
		[ "$(printf '%s\n%s\n' "$min_os" "$minos" | sort -V | tail -n 1)" = "$min_os" ] || echo "$minos ${f#"$app"/}"
	done
done)
[ -z "$too_new" ] || { echo "Binaries need a newer macOS than $min_os:" >&2; echo "$too_new" >&2; exit 1; }

# Every Mach-O inside must carry our Developer ID and the hardened runtime,
# or notarization rejects it. Static libraries (the FFGL SDK's libpng and zlib,
# for building plugins) can't be signed and needn't be.
bad=0
find "$app" -type f | while read -r f; do
	kind=$(file -b "$f")
	case "$kind" in Mach-O*) ;; *) continue;; esac
	case "$kind" in *"ar archive"*) continue;; esac
	info=$(codesign -dvv "$f" 2>&1) || { echo "unsigned: $f" >&2; exit 1; }
	case "$info" in *"Authority=Developer ID Application"*) ;; *) echo "not Developer ID: $f" >&2; exit 1;; esac
	case "$info" in *"(runtime)"*) ;; *) echo "no hardened runtime: $f" >&2; exit 1;; esac
done || bad=1
[ "$bad" = 0 ] || exit 1
codesign --verify --deep --strict "$app"
echo "Signature OK"

# The signed app must work: its headless self-test converts and builds one of
# GLim's own shaders (needs CMake and the Xcode tools, as for users), then
# starts Syphon, NDI and OSC and fetches GitHub's releases list (the update
# check's HTTPS, with the bundled certificates). It always exits 0, so read its log.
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

out="$repo/_release"
stage="$out/GLim-$version"
zip="$out/GLim-$version-macos.zip"
rm -rf "$out"; mkdir -p "$stage"

if [ "${GLIM_NOTARIZE:-1}" != "0" ]; then
	profile=${GLIM_NOTARY_PROFILE:-whorld-notary}
	submit="$out/notarize.zip"
	ditto -c -k --keepParent "$app" "$submit"
	echo "Notarizing (usually a few minutes)..."
	result=$(xcrun notarytool submit "$submit" --keychain-profile "$profile" --wait --output-format json)
	rm -f "$submit"
	id=$(printf '%s' "$result" | sed -n 's/.*"id" *: *"\([^"]*\)".*/\1/p')
	case "$result" in
	*'"status":"Accepted"'*|*'"status" : "Accepted"'*) ;;
	*)
		echo "Notarization failed: $result" >&2
		[ -n "$id" ] && xcrun notarytool log "$id" --keychain-profile "$profile" >&2
		exit 1;;
	esac
	# A zip can't be stapled, so staple the app (Gatekeeper then accepts it offline)
	xcrun stapler staple -q "$app"
	xcrun stapler validate -q "$app"
	spctl --assess --type execute -v "$app"
fi

ditto "$app" "$stage/GLim.app"
for f in LICENSE.txt THIRD_PARTY_NOTICES.txt USER_MANUAL.html original-shaders touchosc; do
	ditto "$repo/dist/$f" "$stage/$f"
done
ditto -c -k --sequesterRsrc --keepParent "$stage" "$zip"
echo "$zip"
