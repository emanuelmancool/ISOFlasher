"""
ISO Downloader - handles finding, downloading, and verifying ISOs
"""

import os
import re
import sys
import time
import hashlib
import threading
import requests
from urllib.parse import urlparse

from os_database import OS_DATABASE


# ── Mirror resolution ──────────────────────────────────────────────────────────

def build_iso_url(os_key, version, arch, edition, language=None):
    """
    Build the actual ISO download URL from the database template.
    Returns (url, checksum_url, checksum_type) or raises ValueError.
    """
    data = OS_DATABASE.get(os_key)
    if not data:
        raise ValueError(f"Unknown OS key: {os_key}")

    template    = data.get("mirror_template", "")
    chk_url     = data.get("checksum_url", "")
    chk_type    = data.get("checksum_type", "sha256")

    # Helper fills
    version     = version or data.get("default_version", "")
    arch        = arch    or data.get("default_arch", "x86_64")
    edition     = edition or data.get("default_edition", "")
    language    = language or data.get("default_language", "")

    # Version major (e.g. "3.20" → "3.20", "24.04.2 LTS" → "24.04.2")
    ver_clean   = version.split()[0] if version else ""   # strips " LTS", " H2" etc
    ver_major   = ".".join(ver_clean.split(".")[:2]) if ver_clean else ""

    # Edition variants — safely default to empty string if None
    edition_str   = edition or ""
    edition_lower = edition_str.lower().replace(" ", "-")
    edition_upper = edition_str.upper()

    def fmt(s):
        if not s:
            return s
        return (s
            .replace("{version}",       ver_clean)
            .replace("{version_major}", ver_major)
            .replace("{arch}",          arch or "")
            .replace("{edition}",       edition_str)
            .replace("{edition_lower}", edition_lower)
            .replace("{edition_upper}", edition_upper)
            .replace("{language}",      language or "")
        )

    iso_url = fmt(template)
    checksum_url = fmt(chk_url) if chk_url else None

    return iso_url, checksum_url, chk_type


def get_filename_from_url(url):
    path = urlparse(url).path
    name = os.path.basename(path).split("?")[0]
    # Already a clean ISO filename
    if name.lower().endswith(".iso") and len(name) > 4:
        return name
    # Useless basename ("download", "", "files" etc) - build from URL path
    if not name or name.lower() in ("download", "files", "get", "iso", "releases", "stable"):
        parts = [p for p in path.split("/") if p and p.lower() not in
                 ("download", "files", "releases", "get", "stable", "current")]
        name = "_".join(parts[-2:]) if parts else "downloaded"
    if not name.lower().endswith(".iso"):
        name = name + ".iso"
    return name


def ping_url(url, timeout=5):
    """Check if a URL is reachable. Returns (ok, status_code)."""
    try:
        r = requests.head(url, timeout=timeout, allow_redirects=True)
        return r.status_code < 400, r.status_code
    except Exception:
        return False, 0


# ── Checksum verification ──────────────────────────────────────────────────────

def compute_hash(filepath, algo="sha256", progress_cb=None):
    """Compute file hash with optional progress callback(pct)."""
    h = hashlib.new(algo)
    size = os.path.getsize(filepath)
    done = 0
    with open(filepath, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)  # 1 MB chunks
            if not chunk:
                break
            h.update(chunk)
            done += len(chunk)
            if progress_cb and size > 0:
                progress_cb(done / size * 100)
    return h.hexdigest()


def fetch_expected_hash(checksum_url, iso_filename, algo="sha256", timeout=15):
    """
    Download checksum file and extract the hash for our ISO.
    Returns expected hash string or None.
    """
    if not checksum_url:
        return None
    try:
        r = requests.get(checksum_url, timeout=timeout)
        r.raise_for_status()
        text = r.text

        # Try to find the line matching our filename
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            # SHA256SUMS format: "hash  filename"
            parts = re.split(r"\s+", line, maxsplit=1)
            if len(parts) == 2:
                hash_val, fname = parts
                # Strip leading * or binary flag
                fname = fname.lstrip("*").strip()
                if os.path.basename(fname).lower() == iso_filename.lower():
                    return hash_val.lower()
            # Some files are just a single hash
            if re.match(r"^[0-9a-f]{32,}$", line):
                return line.lower()

        return None
    except Exception as e:
        return None


def verify_iso(filepath, checksum_url, iso_filename, algo="sha256", progress_cb=None, log_cb=None):
    """
    Full verification flow.
    Returns (verified: bool, message: str)
    """
    if log_cb:
        log_cb(f"Fetching checksum from mirror...")

    expected = fetch_expected_hash(checksum_url, iso_filename, algo)

    if not expected:
        if log_cb:
            log_cb("⚠  Could not fetch checksum — skipping verification")
        return None, "Checksum unavailable"

    if log_cb:
        log_cb(f"Computing {algo.upper()} hash (this may take a moment)...")

    actual = compute_hash(filepath, algo, progress_cb)

    if actual == expected:
        if log_cb:
            log_cb(f"✓  Checksum verified OK")
        return True, "OK"
    else:
        if log_cb:
            log_cb(f"✗  Checksum MISMATCH — file may be corrupted!")
            log_cb(f"   Expected: {expected[:16]}...")
            log_cb(f"   Got:      {actual[:16]}...")
        return False, "MISMATCH"


# ── Downloader ─────────────────────────────────────────────────────────────────

class ISODownload:
    """
    Manages a single ISO download with progress, speed, ETA, and pause/cancel.
    """

    def __init__(self, url, dest_dir, filename=None,
                 on_progress=None, on_log=None, on_done=None, on_error=None):
        self.url       = url
        self.dest_dir  = dest_dir
        self.filename  = filename or get_filename_from_url(url)
        self.filepath  = os.path.join(dest_dir, self.filename)

        self.on_progress = on_progress  # cb(pct, speed_str, eta_str, downloaded, total)
        self.on_log      = on_log       # cb(msg)
        self.on_done     = on_done      # cb(filepath)
        self.on_error    = on_error     # cb(msg)

        self._cancel     = False
        self._pause      = False
        self._thread     = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def cancel(self):
        self._cancel = True

    def pause(self):
        self._pause = True

    def resume(self):
        self._pause = False

    def _log(self, msg):
        if self.on_log:
            self.on_log(msg)

    def _run(self):
        try:
            os.makedirs(self.dest_dir, exist_ok=True)

            self._log(f"Connecting to mirror...")
            ok, code = ping_url(self.url)
            if not ok:
                raise ConnectionError(f"Mirror unreachable (HTTP {code}): {self.url}")

            self._log(f"Mirror OK — starting download")
            self._log(f"Saving to: {self.filepath}")

            response = requests.get(self.url, stream=True, timeout=30)
            response.raise_for_status()

            total = int(response.headers.get("content-length", 0))
            downloaded = 0
            start_time = time.time()
            last_log_time = start_time

            with open(self.filepath, "wb") as f:
                for chunk in response.iter_content(chunk_size=1024 * 512):  # 512 KB
                    if self._cancel:
                        self._log("Download cancelled.")
                        if os.path.exists(self.filepath):
                            os.remove(self.filepath)
                        return

                    while self._pause:
                        time.sleep(0.2)

                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)

                        elapsed = time.time() - start_time
                        speed = downloaded / elapsed if elapsed > 0 else 0
                        pct = (downloaded / total * 100) if total > 0 else 0

                        # ETA
                        remaining = total - downloaded
                        eta_sec = int(remaining / speed) if speed > 0 else 0
                        eta_str = _fmt_eta(eta_sec)
                        speed_str = _fmt_speed(speed)

                        if self.on_progress:
                            self.on_progress(pct, speed_str, eta_str, downloaded, total)

                        # Log every 10%
                        now = time.time()
                        if now - last_log_time >= 5:
                            self._log(f"  {_fmt_size(downloaded)} / {_fmt_size(total)} — {speed_str} — {eta_str}")
                            last_log_time = now

            self._log(f"Download complete: {self.filename}")
            if self.on_done:
                self.on_done(self.filepath)

        except Exception as e:
            self._log(f"Error: {e}")
            if self.on_error:
                self.on_error(str(e))


# ── Formatting helpers ─────────────────────────────────────────────────────────

def _fmt_speed(bps):
    if bps >= 1024 ** 2:
        return f"{bps / 1024**2:.1f} MB/s"
    elif bps >= 1024:
        return f"{bps / 1024:.0f} KB/s"
    return f"{bps:.0f} B/s"


def _fmt_size(b):
    if b >= 1024 ** 3:
        return f"{b / 1024**3:.2f} GB"
    elif b >= 1024 ** 2:
        return f"{b / 1024**2:.0f} MB"
    return f"{b / 1024:.0f} KB"


def _fmt_eta(seconds):
    if seconds <= 0:
        return "calculating..."
    if seconds < 60:
        return f"{seconds}s remaining"
    m, s = divmod(seconds, 60)
    if m < 60:
        return f"{m}m {s}s remaining"
    h, m = divmod(m, 60)
    return f"{h}h {m}m remaining"


# ── Windows ISO special handling ───────────────────────────────────────────────

WINDOWS_KEYS = {"windows 10", "windows 11"}

def is_windows_iso(os_key):
    return os_key in WINDOWS_KEYS

def get_windows_recommendation():
    """
    Returns a message explaining how to get Windows ISOs.
    Windows ISOs need the Media Creation Tool or direct phone-UA trick.
    """
    return (
        "Windows ISOs are not directly downloadable via standard mirrors.\n\n"
        "Recommended methods:\n"
        "  1. Microsoft's official Media Creation Tool (easiest)\n"
        "  2. Use a phone/tablet browser to visit microsoft.com/software-download\n"
        "     (mobile UA bypasses the tool requirement and shows direct ISO links)\n"
        "  3. Use Rufus — it can download Windows ISOs directly and flash them!\n\n"
        "Download Rufus (free): https://rufus.ie"
    )


# ── Flash-not-supported recommendation ────────────────────────────────────────

def get_rufus_recommendation(reason=""):
    """
    Called when flashing is not possible — recommend Rufus.
    """
    msg = "This ISO cannot be flashed directly by ISOFlasher"
    if reason:
        msg += f" ({reason})"
    msg += (
        ".\n\nWe recommend using Rufus, a free and trusted tool:\n"
        "  → https://rufus.ie\n\n"
        "Rufus supports bootable USB creation for virtually any OS\n"
        "and handles complex ISOs (like Windows) automatically."
    )
    return msg


if __name__ == "__main__":
    # Quick test of URL building
    url, chk, algo = build_iso_url("ubuntu", "22.04 LTS", "x86_64", "Desktop")
    print(f"Ubuntu URL:      {url}")
    print(f"Checksum URL:    {chk}")
    print(f"Algo:            {algo}")
    print()
    url2, chk2, algo2 = build_iso_url("kali", "2024.2", "x86_64", "Installer")
    print(f"Kali URL:        {url2}")
    print(f"Checksum URL:    {chk2}")
    print()
    print(f"Windows special: {is_windows_iso('windows 11')}")
    print()
    print(get_rufus_recommendation("ISO uses hybrid partition scheme"))
