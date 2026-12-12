"""Update checking: is a newer GLim on GitHub's releases page?

GLim asks GitHub's public releases list (no account, no key) and compares the
newest release's tag with its own __version__. Only GLim's version is sent, in
the User-Agent. Someone running a beta is offered betas; someone running a full
release only full releases. Installing stays up to the user: GLim opens the
release page. The window side (when to check, the prompt) is in
src/main_gui.py; the settings live in prefs.json under "updates":

  {"auto": true, "last_check": 1765400000.0, "skip": "0.9.0-beta.5"}
"""
import json
import os
import re
import ssl
import time
import urllib.request

from . import __version__, prefs

RELEASES_URL = "https://api.github.com/repos/bzsqrl/GLim/releases?per_page=30"
RELEASES_PAGE = "https://github.com/bzsqrl/GLim/releases"
DAY = 24 * 60 * 60


class Version:
    """A release version as the tags write it, with or without the "v":
    0.9.0, or 0.9.0-beta.4 (semantic versioning: a pre-release comes before
    the release of the same number)."""

    def __init__(self, text):
        s = text.strip()
        if s[:1] in ("v", "V"):
            s = s[1:]
        core, _, pre = s.partition("-")
        nums = core.split(".")
        if not 1 <= len(nums) <= 3 or not all(n.isdigit() for n in nums):
            raise ValueError(f"not a version: {text!r}")
        self.core = tuple(int(n) for n in nums) + (0,) * (3 - len(nums))
        self.pre = tuple(pre.split(".")) if pre else ()

    @property
    def prerelease(self):
        return bool(self.pre)

    def __str__(self):
        return ".".join(map(str, self.core)) + ("-" + ".".join(self.pre) if self.pre else "")

    @property
    def display(self):
        """"0.9.0 beta 4", as the release titles put it"""
        words = ["RC" if p == "rc" else p for p in self.pre]
        return " ".join([".".join(map(str, self.core))] + words)

    def _key(self):
        # A full release sorts after its pre-releases; in a pre-release label,
        # numbers compare as numbers and come before words.
        pre = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in self.pre)
        return self.core, not self.pre, pre

    def __lt__(self, other):
        return self._key() < other._key()

    def __eq__(self, other):
        return isinstance(other, Version) and self._key() == other._key()


def parse_version(text):
    try:
        return Version(text)
    except (ValueError, AttributeError):
        return None


def current():
    """This build's version. GLIM_UPDATE_TEST_VERSION=<version> pretends to be
    another, for testing."""
    return parse_version(os.environ.get("GLIM_UPDATE_TEST_VERSION") or __version__)


class Release:
    def __init__(self, version, title, notes, page):
        self.version, self.title, self.notes, self.page = version, title, notes, page


# ── Settings (prefs.json) ─────────────────────────────────────────────────────

def _settings():
    s = prefs.load().get("updates")
    return s if isinstance(s, dict) else {}


def _set(**values):
    data = prefs.load()
    s = data.get("updates")
    if not isinstance(s, dict):
        s = data["updates"] = {}
    s.update(values)
    try:
        prefs.save(data)
    except OSError as e:                # a convenience; never get in the way
        print(f"GLim: couldn't save update settings ({e})")


def auto_enabled():
    return _settings().get("auto", True) is not False


def set_auto(on):
    _set(auto=bool(on))


def skip(version):
    _set(skip=str(version))


def due():
    """Automatic checks are on and the last check was a day or more ago."""
    last = _settings().get("last_check", 0)
    return auto_enabled() and not (isinstance(last, (int, float)) and time.time() - last < DAY)


# ── Checking ──────────────────────────────────────────────────────────────────

def _ssl_context():
    # The packaged app's Python can't count on finding the system's certificates
    # (on macOS it looks in its build's own folder), so use certifi's, bundled with it.
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def fetch(timeout=20):
    """Published releases (not drafts) from GitHub, newest first as GitHub
    lists them. Raises OSError (no network, GitHub's answer) or ValueError."""
    me = current()
    req = urllib.request.Request(RELEASES_URL, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"GLim/{me or __version__}",
    })
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as r:
        data = json.load(r)
    if not isinstance(data, list):
        raise ValueError("GitHub's answer wasn't a list of releases")
    releases = []
    for r in data:
        if not isinstance(r, dict) or r.get("draft"):
            continue
        v = parse_version(r.get("tag_name") or "")
        page = r.get("html_url") or RELEASES_PAGE
        if v is None or not page.startswith("https://github.com/"):
            continue
        releases.append(Release(v, r.get("name") or f"GLim {v.display}", r.get("body") or "", page))
    return releases


def newer(releases, manual=False):
    """The newest release worth offering, or None: newer than this build,
    a full release unless this build is a pre-release, and (unless checking
    by hand) not one the user chose to skip."""
    me = current()
    if me is None:
        return None
    skipped = None if manual else _settings().get("skip")
    best = None
    for r in releases:
        if not me < r.version or (r.version.prerelease and not me.prerelease):
            continue
        if str(r.version) == skipped:
            continue
        if best is None or best.version < r.version:
            best = r
    return best


def check(manual=False):
    """Fetch and pick: (release or None, error text or None). Records the
    time of a successful check. Safe to call from a background thread."""
    try:
        releases = fetch()
    except Exception as e:                  # no network, a firewall, GitHub's rate limit
        reason = getattr(e, "reason", None) or e
        return None, str(reason)
    _set(last_check=time.time())
    return newer(releases, manual), None


def summary(markdown, max_lines=14):
    """The notes' "What's new" / "New in …" section, or else what comes before
    their first heading, as plain text for the prompt."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    start = next((i for i, l in enumerate(lines)
                  if re.match(r"#+\s*(What's new|New in)", l, re.I)), -1)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("#")), len(lines))
    lines = [l for l in lines[start + 1:end] if not l.lstrip().startswith("|")][:max_lines]
    text = "\n".join(lines).strip()
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)     # links keep their words
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"(?m)^\s*[-*] ", "• ", text)
    text = re.sub(r"(?m)^#+\s*", "", text)
    return text
