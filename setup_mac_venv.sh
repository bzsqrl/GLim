#!/bin/sh
# Creates venv, GLim's macOS environment: the python.org Python (universal2,
# with Tk 9) and every package for both Apple silicon and Intel.
#   sh setup_mac_venv.sh
# Needs Python 3.15 from python.org (the macOS 64-bit universal2 installer);
# Homebrew's Python is built for one CPU type only.
# Packages without a universal2 wheel (cyndilib, glfw, numpy, Pillow,
# pugixml-cython) are installed from their Apple silicon wheels, then each
# compiled file gets the Intel half from the Intel wheel (lipo). (delocate-merge
# can't: cyndilib's NDI library is already universal in both.) Versions come
# from requirements.txt.
set -eu
PYTHON_VERSION=3.15
repo=$(cd "$(dirname "$0")" && pwd)
py=${GLIM_BASE_PYTHON:-/Library/Frameworks/Python.framework/Versions/$PYTHON_VERSION/bin/python$PYTHON_VERSION}
[ -x "$py" ] || { echo "Missing $py: install Python $PYTHON_VERSION from python.org" >&2; exit 1; }
case "$(lipo -archs "$py")" in
	*x86_64*arm64*|*arm64*x86_64*) ;;
	*) echo "$py is not a universal Python: use the python.org installer" >&2; exit 1;;
esac

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for arch in arm64 x86_64; do
	"$py" -m pip download -q --disable-pip-version-check --only-binary=:all: \
		--python-version "$PYTHON_VERSION" --platform "macosx_13_0_$arch" \
		-r "$repo/requirements.txt" -d "$work/$arch"
done

venv="$repo/venv"
rm -rf "$venv"
"$py" -m venv "$venv"
"$venv/bin/python" -m pip install -q --disable-pip-version-check --no-index --no-deps "$work"/arm64/*.whl
# Add the Intel half to every compiled file that lacks it, from the Intel wheels
"$venv/bin/python" - "$work" <<'PY'
import os, subprocess, sys, sysconfig, zipfile
work = sys.argv[1]
site = sysconfig.get_paths()["purelib"]
MACHO = (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xce\xfa\xed\xfe")
def archs(path):
    return subprocess.run(["lipo", "-archs", path], capture_output=True, text=True, check=True).stdout.split()
for name in sorted(os.listdir(os.path.join(work, "x86_64"))):
    if name.endswith(("-any.whl", "_universal2.whl")):
        continue
    added = 0
    with zipfile.ZipFile(os.path.join(work, "x86_64", name)) as z:
        for info in z.infolist():
            data = z.read(info) if not info.is_dir() else b""
            if data[:4] not in MACHO:
                continue
            target = os.path.join(site, info.filename)
            intel = os.path.join(work, "intel.bin")
            with open(intel, "wb") as f:
                f.write(data)
            if not os.path.exists(target):           # only in the Intel wheel
                os.makedirs(os.path.dirname(target), exist_ok=True)
                os.replace(intel, target)
            elif "x86_64" not in archs(target):
                subprocess.run(["lipo", "-create", target, intel, "-output", target], check=True)
            else:
                continue
            added += 1
    print(f"universal: {name.split('-')[0]} ({added} files)")
PY
"$venv/bin/python" -m pip check
echo "$venv ready ($("$venv/bin/python" -c 'import sys, tkinter; print(sys.version.split()[0], "Tk", tkinter.Tcl().eval("info patchlevel"))'))"
