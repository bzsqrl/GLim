#!/bin/sh
# Builds a universal Tk 9 drag-and-drop library (tkdnd) for GLim.app.
# tkinterdnd2's own Tk 9 builds aren't enough: it has none for Intel Macs (it falls
# back to its Tk 8.6 build there, which can't load, so the app won't start), and
# its Apple silicon one needs macOS 14, while the app runs on 13.
#   sh build_tkdnd_mac.sh
# Output: libs/tkdnd/osx-arm64-tcl9/ and osx-x64-tcl9/ (gitignored), which
# GLim.spec bundles in place of tkinterdnd2's folders of those names. Each
# gets its own copy of the universal library: PyInstaller bundles one file only
# once, so a shared source file would leave one folder without it.
#
# Source: the tkdnd fork tkinterdnd2's maintainers build their binaries from,
# at the version tkinterdnd2 bundles. It links against the Tcl/Tk stub
# libraries of the python.org Python in venv (or $GLIM_PYTHON), and
# needs Tk's private headers, which that Python doesn't ship, from the official
# Tcl/Tk source of the same version. Updating tkinterdnd2 or Python may need a
# new commit or checksums below; the script stops if anything doesn't match.
set -eu
TKDND_REPO=https://github.com/Squiblydoo/tkdnd.git
TKDND_COMMIT=f2b256ecf374595fa20005c479655e9fd72889f8	# version 2.10.3
TCLTK_VERSION=9.0.5
TCL_SHA256=30976086a2aa577dca715736085d089ba32b4171f4fdac1798e115cf1b4e678d
TK_SHA256=89034276e316d4b0df9c94f3e7437e574d574751fc74880fc8bf0fffed69c629

repo=$(cd "$(dirname "$0")" && pwd)
python=${GLIM_PYTHON:-$repo/venv/bin/python}
out="$repo/libs/tkdnd"

# The Python's Tk version, its stub libraries, and tkinterdnd2's Tcl 9 scripts
eval "$("$python" - <<'EOF'
import os, sys, tkinter, tkinterdnd2
print(f"tk_version={tkinter.Tcl().eval('info patchlevel')}")
print(f"frameworks='{os.path.join(sys.base_prefix, 'Frameworks')}'")
print(f"dnd_scripts='{os.path.join(os.path.dirname(tkinterdnd2.__file__), 'tkdnd', 'osx-arm64-tcl9')}'")
EOF
)"
[ "$tk_version" = "$TCLTK_VERSION" ] ||
	{ echo "Python has Tk $tk_version, this script is pinned to $TCLTK_VERSION: update it" >&2; exit 1; }
tclstub="$frameworks/Tcl.framework/libtclstub.a"
tkstub="$frameworks/Tk.framework/libtkstub.a"
for f in "$tclstub" "$tkstub"; do
	[ -f "$f" ] || { echo "Missing $f: use the python.org Python (sh setup_mac_venv.sh)" >&2; exit 1; }
done
dylib=$(cd "$dnd_scripts" && ls libtcl9tkdnd*.dylib)	# libtcl9tkdnd2.10.3.dylib
dnd_version=$(echo "$dylib" | sed 's/^libtcl9tkdnd\(.*\)\.dylib$/\1/')

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
git clone -q "$TKDND_REPO" tkdnd
git -C tkdnd checkout -q "$TKDND_COMMIT"
[ "$(cat tkdnd/VERSION)" = "$dnd_version" ] ||
	{ echo "tkdnd source is $(cat tkdnd/VERSION), tkinterdnd2 bundles $dnd_version: update TKDND_COMMIT" >&2; exit 1; }
for lib in tcl tk; do
	curl -fsSL -o "$lib.tar.gz" "https://downloads.sourceforge.net/project/tcl/Tcl/$TCLTK_VERSION/$lib$TCLTK_VERSION-src.tar.gz"
done
echo "$TCL_SHA256  tcl.tar.gz" | shasum -a 256 -c -s
echo "$TK_SHA256  tk.tar.gz" | shasum -a 256 -c -s
tar xzf tcl.tar.gz
tar xzf tk.tar.gz
tcl="$work/tcl$TCLTK_VERSION"
tk="$work/tk$TCLTK_VERSION"

# The same sources and flags as tkdnd's CMakeLists.txt for macOS
cd tkdnd
clang -dynamiclib -arch arm64 -arch x86_64 -mmacosx-version-min=11.0 -O2 \
	-std=gnu99 -fobjc-arc -DMAC_TK_COCOA -DMAC_OSX_TK -DUSE_TCL_STUBS -DUSE_TK_STUBS -DTCL_THREADS \
	-DPACKAGE_NAME='"tkdnd"' -DPACKAGE_VERSION="\"$dnd_version\"" \
	-DPACKAGE_NAME_VERSION="\"tkdnd$dnd_version\"" -DTKDND_PACKAGE='"tkdnd"' \
	-I"$tcl/generic" -I"$tcl/unix" -I"$tk/generic" -I"$tk/macosx" -I"$tk/xlib" -Igeneric \
	-x objective-c macosx/macdnd.m generic/TkDND_Cursors.c -x none "$tclstub" "$tkstub" \
	-framework Cocoa -framework Carbon -install_name "$dylib" -o "$work/$dylib"

rm -rf "$out"
for folder in osx-arm64-tcl9 osx-x64-tcl9; do
	mkdir -p "$out/$folder"
	cp "$work/$dylib" "$out/$folder/"
	for f in "$dnd_scripts"/*.tcl; do
		case "$(basename "$f")" in tkdnd_windows.tcl|tkdnd_unix.tcl) ;; *) cp "$f" "$out/$folder/";; esac
	done
	echo "$out/$folder/$dylib ($(lipo -archs "$out/$folder/$dylib"))"
done
