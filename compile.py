import glob
import shutil
import subprocess
import sys
import os

def seal_mac_app(app):
    """Re-sign GLim.app so `codesign --verify --deep --strict` passes: with the
    Developer ID in GLIM_SIGN_IDENTITY (mac_release.sh sets it), hardened runtime
    and a timestamp, as notarization needs, or else ad hoc.
    PyInstaller signs the binaries but leaves the app without a resource seal,
    and Syphon.framework (from syphon-python's wheel, which can't hold symlinks)
    has real folders at its top level where a framework has symlinks into
    Versions/Current, which codesign rejects. Relink those, sign each framework,
    then the app."""
    identity = os.environ.get("GLIM_SIGN_IDENTITY")
    sign = ["codesign", "--force", "--sign", identity or "-"]
    if identity:
        sign += ["--options", "runtime", "--timestamp"]
    frameworks = sorted(glob.glob(os.path.join(app, "Contents", "Frameworks", "**", "*.framework"),
                                  recursive=True), key=len, reverse=True)     # nested ones first
    for fw in frameworks:
        for name in os.listdir(fw):
            path = os.path.join(fw, name)
            if name == "Versions" or os.path.islink(path):
                continue
            if os.path.exists(os.path.join(fw, "Versions", "Current", name)):
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
                os.symlink(os.path.join("Versions", "Current", name), path)
        subprocess.check_call(sign + [fw])
    # The app's entitlements (assets/entitlements.plist): its Intel code needs them
    subprocess.check_call(sign + ["--entitlements", os.path.join("assets", "entitlements.plist"), app])
    subprocess.check_call(["codesign", "--verify", "--deep", "--strict", app])

def package_files(root):
    """What goes in the zip with the app, written into dist/: GLim's own
    shaders, the TouchOSC layouts, the license, the third-party notices (for
    what this platform's build bundles) and the user manual as HTML."""
    dist = os.path.join(root, "dist")
    for folder in ("original-shaders", "touchosc"):
        dst = os.path.join(dist, folder)
        if os.path.isdir(dst):
            shutil.rmtree(dst)          # so files removed from the repo go too
        shutil.copytree(os.path.join(root, folder), dst)
    shutil.copyfile(os.path.join(root, "LICENSE.txt"), os.path.join(dist, "LICENSE.txt"))
    for tool in ("make_notices.py", "build_manual.py"):
        subprocess.check_call([sys.executable, os.path.join(root, "tools", tool), dist], cwd=root)

def build():
    print("Starting GLim build process...")

    # Check if pyinstaller is installed
    try:
        import PyInstaller
    except ImportError:
        print("PyInstaller not found. Installing...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    # Run pyinstaller using the .spec file (it handles Windows and macOS)
    print("Running PyInstaller...")
    cmd = [sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "GLim.spec"]

    root = os.path.dirname(os.path.abspath(__file__))
    try:
        subprocess.check_call(cmd, cwd=root)
        if sys.platform == "darwin":
            print("Sealing the app's code signature...")
            seal_mac_app(os.path.join(root, "dist", "GLim.app"))
        print("Writing the package files...")
        package_files(root)
        print("\nBuild successful!")
        if sys.platform == "darwin":
            print("You can find GLim.app in the 'dist' folder.")
        else:
            print("You can find GLim.exe in the 'dist' folder.")
        print("The rest of the package (original shaders, TouchOSC layouts, license, notices, manual) is there too.")
    except subprocess.CalledProcessError as e:
        print(f"\nBuild failed with error: {e}")
        sys.exit(1)     # so scripts that run this see the failure

if __name__ == "__main__":
    build()
