"""
Windows ISO fetcher.

Microsoft's download API requires an interactive browser session with session
tokens, cookies, and fingerprinting that cannot be replicated programmatically
— even Rufus got blocked by Microsoft in early 2026.

Our approach: open the official Microsoft page in the user's browser with the
correct URL and guide them through the 2-click process, OR recommend Rufus
which handles this internally via a signed PowerShell script.
"""

import webbrowser

# Official Microsoft download pages
WIN_PAGES = {
    "windows 11": "https://www.microsoft.com/en-us/software-download/windows11",
    "windows 10": "https://www.microsoft.com/en-us/software-download/windows10ISO",
}

# Rufus download page
RUFUS_URL = "https://rufus.ie"


def get_windows_iso_url(os_key, version, language="English",
                        arch="x86_64", edition="Home/Pro", log_cb=None):
    """
    Windows ISOs cannot be downloaded programmatically — Microsoft's API
    requires an interactive browser session with short-lived tokens.

    Instead, we raise a WindowsISOError that the GUI catches and shows
    the user a helpful dialog with two options:
      1. Open the official Microsoft page (manual 2-click download)
      2. Use Rufus which handles this internally
    """
    raise WindowsISOError(os_key, version, language, arch)


class WindowsISOError(Exception):
    """Raised when Windows ISO download is requested — triggers the GUI dialog."""
    def __init__(self, os_key, version, language, arch):
        self.os_key   = os_key
        self.version  = version
        self.language = language
        self.arch     = arch
        self.page_url = WIN_PAGES.get(os_key, WIN_PAGES["windows 11"])
        super().__init__("Windows ISO requires browser download")


def open_microsoft_page(os_key):
    """Open the official Microsoft download page in the default browser."""
    url = WIN_PAGES.get(os_key, WIN_PAGES["windows 11"])
    webbrowser.open(url)
    return url


def open_rufus():
    """Open Rufus download page."""
    webbrowser.open(RUFUS_URL)

