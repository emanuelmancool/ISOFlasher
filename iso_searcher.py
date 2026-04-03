"""
ISO Searcher — finds ISOs for unknown OSes via web search,
then optionally verifies the link using the Groq API.

Search backends (tried in order):
  1. DuckDuckGo HTML (no API key)
  2. Google scrape via requests (fallback)
  3. Direct URL guessing for well-known patterns

Groq verification: if API key present, asks llama3 whether
the found link looks like a legit official source.
"""

import re
import requests
from urllib.parse import unquote, urlparse, quote_plus

# ── Constants ──────────────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

TRUSTED_DOMAINS = [
    "sourceforge.net", "github.com", "github.io", "fosshub.com",
    "osdn.net", "kernel.org", "cdimage", "releases.", "download.",
    "mirror.", "distrowatch.com", "getfedora.org", "ubuntu.com",
    "debian.org", "archlinux.org", "linuxmint.com", "zoringroup.com",
    "elementary.io", "manjaro.org", "opensuse.org", "tails.net",
    "kali.org", "alpinelinux.org", "reactos.org", "pop-os.org",
]

SKETCHY_DOMAINS = [
    "softonic", "cnet.com", "download.com", "filehippo", "malavida",
    "uptodown", "softpedia", "brothersoft", "freewarefiles",
    "filecluster", "snapfiles", "filecr", "getintopc",
    # Low-quality mirror/fan sites
    "linuxfreedom", "osboxes", "techspot.com/downloads",
    "majorgeeks", "fileour", "downloadastro",
]

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL   = "llama-3.3-70b-versatile"  # current fast free model as of 2026

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


# ── Main entry point ───────────────────────────────────────────────────────────

def search_iso_online(os_name, log_cb=None):
    """
    Search for an ISO download for the given OS name.
    Tries multiple backends in order.
    Returns (url, source_name) or None.
    """
    def log(m):
        if log_cb: log_cb(m)

    # Try each backend
    backends = [
        ("DuckDuckGo", _search_ddg),
        ("Google",     _search_google),
    ]

    for name, fn in backends:
        log(f"Searching via {name}...")
        try:
            result = fn(os_name, log)
            if result:
                url, source = result
                log(f"Found on {source}: {url[:60]}{'...' if len(url)>60 else ''}")
                return url, source
        except Exception as e:
            log(f"{name} failed: {e}")
            continue

    log("All search backends exhausted — no ISO found.")
    return None


# ── DuckDuckGo backend ─────────────────────────────────────────────────────────

def _search_ddg(os_name, log):
    queries = [
        f"{os_name} ISO download official",
        f"download {os_name} ISO image",
    ]
    for query in queries:
        result = _ddg_query(query, os_name, log)
        if result:
            return result
    return None


def _ddg_query(query, os_name, log):
    try:
        r = SESSION.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query, "kl": "us-en"},
            timeout=12
        )
        r.raise_for_status()
        return _extract_best_result(r.text, os_name, log)
    except Exception as e:
        log(f"DDG query error: {e}")
        return None


# ── Google backend ─────────────────────────────────────────────────────────────

def _search_google(os_name, log):
    queries = [
        f"{os_name} ISO download official",
        f"{os_name} linux ISO direct download",
    ]
    for query in queries:
        result = _google_query(query, os_name, log)
        if result:
            return result
    return None


def _google_query(query, os_name, log):
    try:
        url = f"https://www.google.com/search?q={quote_plus(query)}&num=10"
        r = SESSION.get(url, timeout=12)
        r.raise_for_status()
        return _extract_best_result(r.text, os_name, log)
    except Exception as e:
        log(f"Google query error: {e}")
        return None


# ── Result extraction ──────────────────────────────────────────────────────────

def _extract_best_result(html, os_name, log):
    """
    Parse HTML search results, score links, and return the best one.
    Also tries to extract direct .iso links from promising pages.
    """
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")

    candidates = []

    # Collect all hrefs
    for a in soup.find_all("a", href=True):
        href = a["href"]

        # Decode DDG redirects
        if "uddg=" in href:
            m = re.search(r"uddg=([^&]+)", href)
            if m:
                href = unquote(m.group(1))

        # Decode Google redirects
        if href.startswith("/url?q="):
            m = re.search(r"/url\?q=([^&]+)", href)
            if m:
                href = unquote(m.group(1))

        if not href.startswith("http"):
            continue

        score = _score_url(href, os_name)
        if score > 0:
            candidates.append((score, href))

    # Sort best first
    candidates.sort(reverse=True)
    seen = set()

    for score, href in candidates:
        domain = _domain(href)
        if domain in seen:
            continue
        seen.add(domain)

        log(f"  Candidate (score {score}): {href[:65]}")

        # Direct ISO link — return immediately
        if href.lower().endswith(".iso"):
            return href, domain

        # Try fetching the page to find a direct ISO link inside it
        direct = _extract_iso_from_page(href, log)
        if direct:
            return direct, domain

        # Return the page itself only if it's from a clearly trusted/official source
        if score >= 12:
            return href, domain

    return None


def _score_url(url, os_name):
    """Score a URL for ISO reliability. Higher = better."""
    low = url.lower()
    os_lower = os_name.lower().replace(" ", "")

    # Immediately skip sketchy domains
    for bad in SKETCHY_DOMAINS:
        if bad in low:
            return 0

    # Skip search engines, social media, wikis
    for skip in ["google.com/search", "bing.com/search", "reddit.com",
                 "wikipedia.org", "youtube.com", "twitter.com", "facebook.com",
                 "duckduckgo.com"]:
        if skip in low:
            return 0

    score = 1

    # Direct ISO file = huge bonus
    if low.endswith(".iso"):
        score += 15

    # Trusted domain
    for good in TRUSTED_DOMAINS:
        if good in low:
            score += 8
            break

    # OS name appears in URL
    for part in [os_lower, os_lower.replace("os", ""), os_lower[:5]]:
        if part and part in low:
            score += 4
            break

    # Download-related path words
    for kw in ["download", "release", "iso", "image", "mirror", "stable", "get"]:
        if f"/{kw}" in low or f"/{kw}s" in low:
            score += 2

    return score


def _extract_iso_from_page(page_url, log):
    """Fetch a page and find a direct .iso link."""
    try:
        r = SESSION.get(page_url, timeout=10, allow_redirects=True)
        r.raise_for_status()

        # Find direct .iso URLs
        iso_links = re.findall(
            r'https?://[^\s"\'<>]+\.iso(?:\?[^\s"\'<>]*)?',
            r.text, re.IGNORECASE
        )

        if iso_links:
            # Prefer trusted domains
            for link in iso_links:
                for good in TRUSTED_DOMAINS:
                    if good in link.lower():
                        return link
            return iso_links[0]

    except Exception:
        pass
    return None


def _domain(url):
    try:
        return urlparse(url).netloc.replace("www.", "")
    except Exception:
        return url[:30]


# ── Groq ISO finder (primary when key present) ─────────────────────────────────

def groq_find_iso(os_name, api_key, log_cb=None):
    """
    Ask Groq to find the official ISO download URL for an OS.
    Much more reliable than web scraping for known-but-unlisted OSes.

    Returns (url, warning) where:
      url     = direct ISO URL string, or None if not found
      warning = None if confident, or a caution string
    """
    def log(m):
        if log_cb: log_cb(m)

    prompt = (
        f'A user wants to download the official ISO for: "{os_name}"\n\n'
        "Your job: provide the official download PAGE URL where the user can download the ISO.\n"
        "Rules:\n"
        "- Return the WEBPAGE where you download from, NOT a direct .iso file link\n"
        "- Only use the official project website (e.g. zoringroup.com, elementary.io)\n"
        "- Do NOT guess or construct direct file URLs - they may be outdated or wrong\n"
        "- If you don't know the official site with HIGH confidence, say UNKNOWN\n"
        "- Never suggest MediaFire, Google Drive, Mega, or random file hosts\n\n"
        "Respond ONLY in this exact format (no other text):\n"
        "URL: <the official download page url or UNKNOWN>\n"
        "CONFIDENCE: HIGH or MEDIUM or LOW\n"
        "SOURCE: one word (e.g. official, sourceforge, github)"
    )

    try:
        r = SESSION.post(
            GROQ_API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": GROQ_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 120,
                "temperature": 0,
            },
            timeout=15
        )

        if r.status_code == 401:
            log("Groq: Invalid API key")
            return None, None

        if r.status_code == 429:
            log("Groq: Rate limited")
            return None, None

        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"].strip()
        log(f"Groq response: {content}")

        # Parse response
        url_m  = re.search(r"URL:\s*(\S+)",        content, re.IGNORECASE)
        conf_m = re.search(r"CONFIDENCE:\s*(\w+)", content, re.IGNORECASE)
        src_m  = re.search(r"SOURCE:\s*(\S+)",     content, re.IGNORECASE)

        url_val  = url_m.group(1).strip()  if url_m  else "UNKNOWN"
        conf_val = conf_m.group(1).upper() if conf_m else "LOW"
        src_val  = src_m.group(1)          if src_m  else "unknown"

        if url_val == "UNKNOWN" or not url_val.startswith("http"):
            log("Groq couldn't find a URL")
            return None, None

        # Reject direct .iso file links — we want download pages only
        if url_val.lower().endswith(".iso"):
            log(f"Groq gave a direct .iso link ({url_val}) — ignoring, we need a page URL")
            return None, None

        # Sanity check — reject obviously bad hosts
        bad_hosts = ["mediafire", "mega.nz", "drive.google", "dropbox", "wetransfer",
                     "zippyshare", "4shared", "rapidshare", "uploaded.net"]
        if any(bad in url_val.lower() for bad in bad_hosts):
            log(f"Groq suggested a bad host ({url_val}) — ignoring")
            return None, None

        log(f"✓ Groq found: {url_val} (confidence: {conf_val}, source: {src_val})")

        # Set warning based on confidence
        if conf_val == "HIGH":
            warning = None
        elif conf_val == "MEDIUM":
            warning = (
                f"Groq found this link with medium confidence (source: {src_val}).\n"
                "Please verify it looks correct before downloading."
            )
        else:
            warning = (
                f"Groq found this link but has low confidence (source: {src_val}).\n"
                "Please verify the URL carefully before downloading or flashing."
            )

        return url_val, warning

    except Exception as e:
        log(f"Groq error: {e}")
        return None, None


# ── Groq verification (used as secondary check if needed) ─────────────────────

def groq_verify_url(url, os_name, api_key, log_cb=None):
    """
    Ask Groq's llama3 whether a URL is a safe, official ISO source.

    Returns (verified: bool|None, verdict: str, warning: str|None)
      True  = looks legit
      False = flagged as sketchy
      None  = Groq call failed, treat as unverified
    """
    def log(m):
        if log_cb: log_cb(m)

    prompt = (
        f'A user wants to download an ISO for: "{os_name}"\n'
        f"Found URL: {url}\n\n"
        "Is this URL a safe, official or well-known trusted source for this OS?\n"
        "Consider: is the domain legitimate? Does it match the official project? "
        "Is it a known mirror or hosting site like SourceForge or GitHub?\n\n"
        "Respond ONLY in this exact format (no other text):\n"
        "VERDICT: SAFE\n"
        "REASON: one sentence\n"
        "or\n"
        "VERDICT: UNSAFE\n"
        "REASON: one sentence"
    )

    try:
        r = SESSION.post(
            GROQ_API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": GROQ_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 80,
                "temperature": 0,
            },
            timeout=15
        )

        if r.status_code == 401:
            log("Groq: Invalid API key — skipping verification")
            return None, "Invalid API key", "Groq verification skipped (bad key)."

        if r.status_code == 429:
            log("Groq: Rate limited — skipping verification")
            return None, "Rate limited", "Groq verification skipped (rate limit)."

        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"].strip()
        log(f"Groq says: {content[:100]}")

        verdict_m = re.search(r"VERDICT:\s*(SAFE|UNSAFE)", content, re.IGNORECASE)
        reason_m  = re.search(r"REASON:\s*(.+)",           content, re.IGNORECASE)

        verdict = verdict_m.group(1).upper() if verdict_m else "UNKNOWN"
        reason  = reason_m.group(1).strip()  if reason_m  else content

        if verdict == "SAFE":
            return True, reason, None
        elif verdict == "UNSAFE":
            return False, reason, f"⚠ Groq flagged this link: {reason}"
        else:
            return None, reason, "Groq returned unclear result — proceed with caution."

    except requests.exceptions.ConnectionError:
        log("Groq: No internet connection")
        return None, "Connection failed", "Groq verification skipped (no connection)."
    except Exception as e:
        log(f"Groq error: {e}")
        return None, str(e), "Groq verification failed — proceed with caution."


# ── Quick test ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    os_name = sys.argv[1] if len(sys.argv) > 1 else "Zorin OS"
    print(f"Searching for: {os_name}")
    result = search_iso_online(os_name, log_cb=print)
    if result:
        url, source = result
        print(f"\nURL:    {url}")
        print(f"Source: {source}")
    else:
        print("Nothing found.")
