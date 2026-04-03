"""
ISOFlasher - Main GUI Application
Classic installer-style UI using Tkinter
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import os
import sys
import json

from os_database import OS_DATABASE
from fuzzy_match import parse_input, get_suggestions, validate_version
from downloader import ISODownload, build_iso_url, verify_iso, get_filename_from_url, is_windows_iso, get_rufus_recommendation
from windows_iso import get_windows_iso_url, WindowsISOError, open_microsoft_page, open_rufus

# ── Config file for settings (Groq key etc.) ──────────────────────────────────
def _get_config_path():
    """Get a persistent config path that works both in dev and as a frozen exe."""
    if getattr(sys, 'frozen', False):
        # Running as PyInstaller exe — use AppData
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        folder = os.path.join(appdata, "ISOFlasher")
    else:
        # Running as plain Python script — use same folder as script
        folder = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "config.json")

CONFIG_PATH = _get_config_path()

def load_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"groq_api_key": "", "first_run": True}

def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


# ── Color palette ──────────────────────────────────────────────────────────────
BG          = "#F0F0F0"   # classic windows gray
HEADER_BG   = "#FFFFFF"
ACCENT      = "#0066CC"   # windows blue
ACCENT_DARK = "#004999"
TEXT        = "#1A1A1A"
SUBTLE      = "#666666"
BORDER      = "#CCCCCC"
WHITE       = "#FFFFFF"
WARN_BG     = "#FFF4CC"
WARN_BORDER = "#E6B800"
SUCCESS     = "#00770A"
ERROR_COLOR = "#CC0000"


class ISOFlasher(tk.Tk):
    def __init__(self):
        super().__init__()

        self.config_data = load_config()

        self.title("ISOFlasher")
        self.geometry("540x420")
        self.resizable(False, False)
        self.configure(bg=BG)

        # Center window
        self.update_idletasks()
        x = (self.winfo_screenwidth() - 540) // 2
        y = (self.winfo_screenheight() - 420) // 2
        self.geometry(f"540x420+{x}+{y}")

        # State
        self.selected_os_key  = None
        self.selected_version = None
        self.selected_arch    = None
        self.selected_edition = None
        self.selected_lang    = None
        self.selected_action  = None  # 'download', 'flash', 'both'
        self.save_path        = None
        self.usb_drive        = None

        # Build layout
        self._build_header()
        self._build_content_area()
        self._build_footer()

        # Show first run tip if needed
        if self.config_data.get("first_run", True):
            self.after(300, self._show_first_run_tip)
            self.config_data["first_run"] = False
            save_config(self.config_data)

        # Start on screen 1
        self.show_screen_1()

    # ── Layout shell ──────────────────────────────────────────────────────────

    def _build_header(self):
        self.header = tk.Frame(self, bg=HEADER_BG, height=70)
        self.header.pack(fill="x", side="top")
        self.header.pack_propagate(False)

        # Thin colored bar at very top
        accent_bar = tk.Frame(self.header, bg=ACCENT, height=4)
        accent_bar.pack(fill="x", side="top")

        header_inner = tk.Frame(self.header, bg=HEADER_BG)
        header_inner.pack(fill="both", expand=True, padx=20, pady=8)

        self.header_title = tk.Label(
            header_inner, text="ISOFlasher", font=("Segoe UI", 14, "bold"),
            bg=HEADER_BG, fg=TEXT
        )
        self.header_title.pack(anchor="w")

        self.header_subtitle = tk.Label(
            header_inner, text="Find, verify, and flash any OS ISO",
            font=("Segoe UI", 9), bg=HEADER_BG, fg=SUBTLE
        )
        self.header_subtitle.pack(anchor="w")

        # Separator
        tk.Frame(self, bg=BORDER, height=1).pack(fill="x")

    def _build_content_area(self):
        self.content = tk.Frame(self, bg=BG)
        self.content.pack(fill="both", expand=True, padx=0, pady=0)

    def _build_footer(self):
        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", side="bottom")

        self.footer = tk.Frame(self, bg=BG, height=50)
        self.footer.pack(fill="x", side="bottom")
        self.footer.pack_propagate(False)

        footer_inner = tk.Frame(self.footer, bg=BG)
        footer_inner.pack(fill="both", expand=True, padx=16, pady=10)

        # Settings button (far left)
        self.btn_settings = tk.Button(
            footer_inner, text="⚙ Settings", font=("Segoe UI", 9),
            bg=BG, fg=SUBTLE, bd=0, cursor="hand2",
            activeforeground=ACCENT, activebackground=BG,
            command=self.open_settings
        )
        self.btn_settings.pack(side="left")

        # Nav buttons (right)
        self.btn_next = tk.Button(
            footer_inner, text="Next  →", font=("Segoe UI", 9, "bold"),
            bg=ACCENT, fg=WHITE, bd=0, padx=18, pady=4,
            cursor="hand2", activebackground=ACCENT_DARK, activeforeground=WHITE,
            relief="flat"
        )
        self.btn_next.pack(side="right")

        self.btn_back = tk.Button(
            footer_inner, text="← Back", font=("Segoe UI", 9),
            bg=BG, fg=TEXT, bd=1, padx=14, pady=4,
            cursor="hand2", relief="flat"
        )
        self.btn_back.pack(side="right", padx=(0, 8))

    def _clear_content(self):
        for w in self.content.winfo_children():
            w.destroy()

    def _set_header(self, title, subtitle):
        self.header_title.config(text=title)
        self.header_subtitle.config(text=subtitle)

    def _section_label(self, parent, text):
        tk.Label(parent, text=text, font=("Segoe UI", 9, "bold"),
                 bg=BG, fg=TEXT).pack(anchor="w", pady=(12, 3))

    # ── First run tip ──────────────────────────────────────────────────────────

    def _show_first_run_tip(self):
        tip = tk.Toplevel(self)
        tip.title("")
        tip.geometry("400x120")
        tip.resizable(False, False)
        tip.configure(bg=WARN_BG)
        tip.transient(self)
        tip.grab_set()

        # Center over main window
        x = self.winfo_x() + (540 - 400) // 2
        y = self.winfo_y() + 60
        tip.geometry(f"400x120+{x}+{y}")

        tk.Frame(tip, bg=WARN_BORDER, height=3).pack(fill="x")
        inner = tk.Frame(tip, bg=WARN_BG, padx=16, pady=12)
        inner.pack(fill="both", expand=True)

        tk.Label(inner, text="💡 Tip: Better unknown OS detection",
                 font=("Segoe UI", 9, "bold"), bg=WARN_BG, fg=TEXT).pack(anchor="w")
        tk.Label(inner,
                 text="For free Groq API key go to console.groq.com\nand paste it in Settings for smarter ISO finding.",
                 font=("Segoe UI", 9), bg=WARN_BG, fg=TEXT, justify="left").pack(anchor="w", pady=4)

        tk.Button(inner, text="Got it", font=("Segoe UI", 9),
                  bg=WARN_BORDER, fg=TEXT, bd=0, padx=12, pady=2,
                  command=tip.destroy, cursor="hand2").pack(anchor="e")

    # ── Settings window ────────────────────────────────────────────────────────

    def open_settings(self):
        win = tk.Toplevel(self)
        win.title("Settings")
        win.geometry("420x180")
        win.resizable(False, False)
        win.configure(bg=BG)
        win.transient(self)
        win.grab_set()

        x = self.winfo_x() + (540 - 420) // 2
        y = self.winfo_y() + 100
        win.geometry(f"420x180+{x}+{y}")

        tk.Frame(win, bg=ACCENT, height=4).pack(fill="x")
        inner = tk.Frame(win, bg=BG, padx=20, pady=16)
        inner.pack(fill="both", expand=True)

        tk.Label(inner, text="Groq API Key", font=("Segoe UI", 9, "bold"),
                 bg=BG, fg=TEXT).pack(anchor="w")
        tk.Label(inner, text="Free at console.groq.com — used for unknown OS detection",
                 font=("Segoe UI", 8), bg=BG, fg=SUBTLE).pack(anchor="w", pady=(0, 6))

        key_var = tk.StringVar(value=self.config_data.get("groq_api_key", ""))
        key_entry = tk.Entry(inner, textvariable=key_var, font=("Segoe UI", 9),
                             width=40, show="•", relief="solid", bd=1)
        key_entry.pack(anchor="w", ipady=3)

        show_var = tk.BooleanVar(value=False)
        def toggle_show():
            key_entry.config(show="" if show_var.get() else "•")
        tk.Checkbutton(inner, text="Show key", variable=show_var,
                       command=toggle_show, bg=BG, font=("Segoe UI", 8)).pack(anchor="w", pady=4)

        def save_settings():
            self.config_data["groq_api_key"] = key_var.get().strip()
            save_config(self.config_data)
            win.destroy()

        tk.Button(inner, text="Save", font=("Segoe UI", 9, "bold"),
                  bg=ACCENT, fg=WHITE, bd=0, padx=20, pady=4,
                  command=save_settings, cursor="hand2").pack(anchor="e")

    # ══════════════════════════════════════════════════════════════════════════
    # SCREEN 1 — OS Input
    # ══════════════════════════════════════════════════════════════════════════

    def show_screen_1(self):
        self._clear_content()
        self._set_header("Select Operating System",
                         "Type the name of the OS you want to install")

        self.btn_back.config(state="disabled", fg=SUBTLE)
        self.btn_next.config(text="Next  →", command=self._screen1_next, state="normal")

        pad = tk.Frame(self.content, bg=BG)
        pad.pack(fill="both", expand=True, padx=28, pady=0)

        # OS name entry
        tk.Label(pad, text="Operating System", font=("Segoe UI", 9, "bold"),
                 bg=BG, fg=TEXT).pack(anchor="w", pady=(20, 3))

        entry_frame = tk.Frame(pad, bg=BG)
        entry_frame.pack(fill="x")

        self.os_entry = tk.Entry(entry_frame, font=("Segoe UI", 11),
                                 relief="solid", bd=1, width=36)
        self.os_entry.pack(side="left", ipady=5)
        self.os_entry.focus()
        self.os_entry.bind("<Return>", lambda e: self._screen1_next())

        # Known OSes hint
        tk.Label(pad, text="Examples: Ubuntu, Windows 11, Kali Linux, Arch, Fedora, Debian...",
                 font=("Segoe UI", 8), bg=BG, fg=SUBTLE).pack(anchor="w", pady=(4, 0))

        # Feedback label (for fuzzy suggestions, errors)
        self.s1_feedback = tk.Label(pad, text="", font=("Segoe UI", 9),
                                    bg=BG, fg=ACCENT, wraplength=460, justify="left")
        self.s1_feedback.pack(anchor="w", pady=(8, 0))

        # Suggestion buttons frame (hidden until needed)
        self.s1_suggest_frame = tk.Frame(pad, bg=BG)
        self.s1_suggest_frame.pack(anchor="w", pady=(4, 0))

    def _screen1_next(self):
        raw = self.os_entry.get().strip()
        if not raw:
            self.s1_feedback.config(text="Please enter an OS name.", fg=ERROR_COLOR)
            return

        os_key, version_hint, match_type = parse_input(raw)

        if match_type == "exact":
            self.selected_os_key = os_key
            self.selected_version = validate_version(os_key, version_hint)
            for w in self.s1_suggest_frame.winfo_children():
                w.destroy()
            self.s1_feedback.config(text="")
            self.show_screen_2()

        elif match_type == "fuzzy":
            display = OS_DATABASE[os_key]["display_name"]
            self._show_did_you_mean(os_key, version_hint, display)

        else:  # unknown
            suggestions = get_suggestions(raw)
            self._show_unknown(raw, suggestions)

    def _show_did_you_mean(self, os_key, version_hint, display_name):
        """Show 'Did you mean X?' inline"""
        self.s1_feedback.config(
            text=f'Did you mean  "{display_name}"?', fg=ACCENT
        )
        for w in self.s1_suggest_frame.winfo_children():
            w.destroy()

        def accept():
            self.selected_os_key = os_key
            self.selected_version = validate_version(os_key, version_hint)
            self.s1_feedback.config(text="")
            for w in self.s1_suggest_frame.winfo_children():
                w.destroy()
            self.show_screen_2()

        tk.Button(self.s1_suggest_frame, text=f"Yes, use {display_name}",
                  font=("Segoe UI", 9), bg=ACCENT, fg=WHITE, bd=0,
                  padx=12, pady=3, cursor="hand2", command=accept).pack(side="left", padx=(0, 8))

        tk.Button(self.s1_suggest_frame, text="No, search anyway",
                  font=("Segoe UI", 9), bg=BG, fg=TEXT, bd=1,
                  padx=12, pady=3, cursor="hand2",
                  command=lambda: self._search_unknown(self.os_entry.get().strip())
                  ).pack(side="left")

    def _show_unknown(self, raw, suggestions):
        """Unknown OS — offer suggestions or search anyway"""
        self.s1_feedback.config(
            text=f'"{raw}" not found in known OS list.', fg=ERROR_COLOR
        )
        for w in self.s1_suggest_frame.winfo_children():
            w.destroy()

        if suggestions:
            tk.Label(self.s1_suggest_frame, text="Did you mean:",
                     font=("Segoe UI", 8), bg=BG, fg=SUBTLE).pack(side="left", padx=(0, 6))
            for key, display, score in suggestions[:2]:
                def make_cb(k, d):
                    return lambda: self._accept_suggestion(k, d)
                tk.Button(self.s1_suggest_frame, text=display,
                          font=("Segoe UI", 9), bg=BG, fg=ACCENT, bd=1,
                          padx=8, pady=2, cursor="hand2",
                          command=make_cb(key, display)).pack(side="left", padx=2)

        # New row for "search anyway"
        row2 = tk.Frame(self.content, bg=BG)
        # Remove old row2s
        for w in self.content.winfo_children():
            if hasattr(w, "_is_row2"):
                w.destroy()
        row2._is_row2 = True
        row2.pack(anchor="w", padx=28, pady=(4, 0))
        tk.Button(row2, text="Search online anyway →",
                  font=("Segoe UI", 9), bg=BG, fg=SUBTLE, bd=0,
                  cursor="hand2",
                  command=lambda: self._search_unknown(raw)).pack(side="left")

    def _accept_suggestion(self, os_key, display_name):
        self.os_entry.delete(0, "end")
        self.os_entry.insert(0, display_name)
        self.selected_os_key = os_key
        self.selected_version = None
        self.s1_feedback.config(text="")
        for w in self.s1_suggest_frame.winfo_children():
            w.destroy()
        self.show_screen_2()

    def _search_unknown(self, raw):
        """Kick off unknown OS search — goes to a loading screen then Screen 2"""
        self.selected_os_key  = None
        self.selected_version = None
        self._unknown_os_name = raw
        self._unknown_iso_url = None
        self._unknown_iso_warning = None
        self.show_screen_unknown_search(raw)

    # ══════════════════════════════════════════════════════════════════════════
    # SCREEN — Unknown OS searching (intermediate loading screen)
    # ══════════════════════════════════════════════════════════════════════════

    def show_screen_unknown_search(self, os_name):
        self._clear_content()
        self._set_header(f'Searching for "{os_name}"',
                         "Looking for an official ISO online...")

        self.btn_back.config(state="disabled", fg=SUBTLE)
        self.btn_next.config(state="disabled", text="Searching...")

        pad = tk.Frame(self.content, bg=BG)
        pad.pack(fill="both", expand=True, padx=28, pady=20)

        self._search_status = tk.Label(pad, text="Initialising search...",
                                       font=("Segoe UI", 9), bg=BG, fg=TEXT)
        self._search_status.pack(anchor="w")

        self._search_bar = ttk.Progressbar(pad, length=460, mode="indeterminate")
        self._search_bar.pack(fill="x", pady=(8, 0))
        self._search_bar.start(12)

        self._search_log = tk.Text(pad, height=5, font=("Consolas", 8),
                                   bg="#1E1E1E", fg="#CCCCCC", relief="flat",
                                   state="disabled", wrap="word")
        self._search_log.pack(fill="x", pady=(14, 0))

        threading.Thread(target=self._do_unknown_search, args=(os_name,), daemon=True).start()

    def _slog(self, msg):
        """Log to the search screen log box."""
        def _write():
            self._search_log.config(state="normal")
            self._search_log.insert("end", f"  {msg}\n")
            self._search_log.see("end")
            self._search_log.config(state="disabled")
        self.after(0, _write)

    def _do_unknown_search(self, os_name):
        """Run web scrape + optional Groq verify in background thread."""
        from iso_searcher import search_iso_online, groq_find_iso

        groq_key = self.config_data.get("groq_api_key", "").strip()

        self._slog(f'Searching for "{os_name} ISO download"...')
        self.after(0, lambda: self._search_status.config(text="Searching online..."))

        if groq_key:
            # Primary: ask Groq to find the official ISO URL directly
            self._slog("Groq API key found — asking Groq for official ISO link...")
            self.after(0, lambda: self._search_status.config(text="Asking Groq AI..."))
            url, warning = groq_find_iso(os_name, groq_key, log_cb=self._slog)

            if url:
                self._unknown_iso_url = url
                self._unknown_iso_warning = warning
                self.after(0, lambda: self._search_done(url, "Groq AI"))
                return
            else:
                self._slog("Groq couldn't find it — falling back to web search...")

        # Fallback: web scraping
        self._slog("Searching via web scraper...")
        result = search_iso_online(os_name, log_cb=self._slog)

        if not result:
            self._slog("No results found.")
            self.after(0, lambda: self._search_failed(os_name))
            return

        url, source_name = result
        self._slog(f"Found candidate: {url[:60]}{'...' if len(url)>60 else ''}")
        self._unknown_iso_url = url
        self._unknown_iso_warning = (
            "This ISO was found via web search without AI verification.\n"
            "We cannot guarantee it is safe or official.\n"
            "Please verify the source before flashing to USB."
        )
        self.after(0, lambda: self._search_done(url, source_name))

    def _search_done(self, url, source_name):
        self._search_bar.stop()
        self._search_status.config(text=f"Found on: {source_name}")
        self.btn_back.config(state="normal", fg=TEXT, command=self.show_screen_1)
        self.btn_next.config(state="normal", text="Next  →",
                             command=lambda: self.show_screen_2(unknown=True))

    def _search_failed(self, os_name):
        self._search_bar.stop()
        self._search_status.config(text="Could not find ISO — try a different name", fg=ERROR_COLOR)
        self.btn_back.config(state="normal", fg=TEXT, command=self.show_screen_1)
        self.btn_next.config(state="disabled", text="Not found")

    # ══════════════════════════════════════════════════════════════════════════
    # SCREEN 2 — Options
    # ══════════════════════════════════════════════════════════════════════════

    def show_screen_2(self, unknown=False):
        self._clear_content()

        os_data = OS_DATABASE.get(self.selected_os_key, {}) if not unknown else {}
        display = os_data.get("display_name", getattr(self, "_unknown_os_name", "Unknown OS"))

        self._set_header(f"Options for {display}",
                         "Configure your download preferences")

        self.btn_back.config(state="normal", fg=TEXT, command=self.show_screen_1)
        self.btn_next.config(text="Next  →", command=self._screen2_next, state="normal")

        pad = tk.Frame(self.content, bg=BG)
        pad.pack(fill="both", expand=True, padx=28, pady=0)

        # Unknown OS: show warning banner if present, then skip dropdowns
        if unknown:
            url = getattr(self, "_unknown_iso_url", None)

            # If somehow we got here with no URL, block next and show error
            if not url:
                tk.Label(pad, text="No ISO URL found. Please go back and search again.",
                         font=("Segoe UI", 9), bg=BG, fg=ERROR_COLOR).pack(anchor="w", pady=(20, 0))
                self.btn_next.config(state="disabled", text="No URL found")
                return

            warning = getattr(self, "_unknown_iso_warning", None)
            if warning:
                warn_box = tk.Frame(pad, bg=WARN_BG, relief="flat")
                warn_box.pack(fill="x", pady=(14, 4))
                tk.Frame(warn_box, bg=WARN_BORDER, height=2).pack(fill="x")
                tk.Label(warn_box, text=warning, font=("Segoe UI", 8),
                         bg=WARN_BG, fg="#7A4F00", padx=10, pady=8,
                         wraplength=440, justify="left").pack(anchor="w")

            tk.Label(pad, text="ISO URL found:", font=("Segoe UI", 9, "bold"),
                     bg=BG, fg=TEXT).pack(anchor="w", pady=(12, 2))

            # Clickable link that opens in browser
            def open_url(event, u=url):
                import webbrowser
                webbrowser.open(u)

            link = tk.Label(pad, text=url, font=("Consolas", 8),
                            bg=BG, fg=ACCENT, wraplength=460, justify="left",
                            cursor="hand2")
            link.pack(anchor="w")
            link.bind("<Button-1>", open_url)
            link.bind("<Enter>", lambda e: link.config(fg=ACCENT_DARK))
            link.bind("<Leave>", lambda e: link.config(fg=ACCENT))

            tk.Label(pad, text="Click the link above to preview it in your browser.",
                     font=("Segoe UI", 8, "italic"), bg=BG, fg=SUBTLE).pack(anchor="w", pady=(4, 0))
            tk.Label(pad, text="No further configuration needed — click Next to continue.",
                     font=("Segoe UI", 8, "italic"), bg=BG, fg=SUBTLE).pack(anchor="w", pady=(2, 0))

            # Store defaults so _screen2_next doesn't crash
            self._var_version = tk.StringVar(value="")
            self._var_arch    = tk.StringVar(value="x86_64")
            self._var_edition = tk.StringVar(value="")
            self._var_lang    = tk.StringVar(value="")
            return

        versions  = os_data.get("versions") or []
        archs     = os_data.get("architectures") or []
        editions  = os_data.get("editions") or []
        languages = os_data.get("languages") or []

        any_shown = False

        def make_row(label, values, default, attr_name):
            nonlocal any_shown
            # Only render if there are actual choices
            if not values:
                var = tk.StringVar(value=default or "")
                setattr(self, attr_name, var)
                return

            any_shown = True
            tk.Label(pad, text=label, font=("Segoe UI", 9, "bold"),
                     bg=BG, fg=TEXT).pack(anchor="w", pady=(12, 2))

            var = tk.StringVar(value=default or values[0])
            setattr(self, attr_name, var)

            cb = ttk.Combobox(pad, textvariable=var, values=values,
                              state="readonly", font=("Segoe UI", 9), width=32)
            cb.pack(anchor="w")

        make_row("Version",      versions,  self.selected_version or os_data.get("default_version"), "_var_version")
        make_row("Architecture", archs,     os_data.get("default_arch"),                              "_var_arch")
        make_row("Edition",      editions,  os_data.get("default_edition"),                           "_var_edition")
        make_row("Language",     languages, os_data.get("default_language", languages[0] if languages else None), "_var_lang")

        if not any_shown:
            tk.Label(pad, text="No additional configuration needed for this OS.",
                     font=("Segoe UI", 9, "italic"), bg=BG, fg=SUBTLE).pack(anchor="w", pady=(20, 0))

    def _screen2_next(self):
        self.selected_version = getattr(self, "_var_version", tk.StringVar()).get() or None
        self.selected_arch    = getattr(self, "_var_arch",    tk.StringVar()).get() or None
        self.selected_edition = getattr(self, "_var_edition", tk.StringVar()).get() or None
        self.selected_lang    = getattr(self, "_var_lang",    tk.StringVar()).get() or None

        # Unknown OS — don't try to download, just open the browser
        if self.selected_os_key is None:
            self.show_screen_3_unknown()
        else:
            self.show_screen_3()

    # ══════════════════════════════════════════════════════════════════════════
    # SCREEN 3 (unknown OS) — Open in browser, done
    # ══════════════════════════════════════════════════════════════════════════

    def show_screen_3_unknown(self):
        self._clear_content()
        url = getattr(self, "_unknown_iso_url", "")
        os_name = getattr(self, "_unknown_os_name", "this OS")

        self._set_header("Open Download Page",
                         "Your browser will open the download page")

        self.btn_back.config(state="normal", fg=TEXT,
                             command=lambda: self.show_screen_2(unknown=True))
        self.btn_next.config(state="normal", text="Open in Browser →",
                             command=lambda: self._open_unknown_in_browser(url))

        pad = tk.Frame(self.content, bg=BG)
        pad.pack(fill="both", expand=True, padx=28, pady=20)

        tk.Label(pad,
                 text=f"ISOFlasher found the download page for {os_name}.",
                 font=("Segoe UI", 10), bg=BG, fg=TEXT).pack(anchor="w")

        tk.Label(pad,
                 text="Click \"Open in Browser\" to open it and download the ISO yourself.",
                 font=("Segoe UI", 9), bg=BG, fg=SUBTLE, wraplength=460,
                 justify="left").pack(anchor="w", pady=(4, 16))

        # URL display
        tk.Label(pad, text="URL:", font=("Segoe UI", 9, "bold"),
                 bg=BG, fg=TEXT).pack(anchor="w")

        def open_url(event, u=url):
            import webbrowser
            webbrowser.open(u)

        link = tk.Label(pad, text=url, font=("Consolas", 8),
                        bg=BG, fg=ACCENT, wraplength=460,
                        justify="left", cursor="hand2")
        link.pack(anchor="w")
        link.bind("<Button-1>", open_url)
        link.bind("<Enter>", lambda e: link.config(fg=ACCENT_DARK))
        link.bind("<Leave>", lambda e: link.config(fg=ACCENT))

        # Instructions box
        info = tk.Frame(pad, bg=WHITE, relief="solid", bd=1)
        info.pack(fill="x", pady=(16, 0))
        info_inner = tk.Frame(info, bg=WHITE, padx=12, pady=10)
        info_inner.pack(fill="x")

        tk.Label(info_inner, text="What to do on the download page:",
                 font=("Segoe UI", 9, "bold"), bg=WHITE, fg=TEXT).pack(anchor="w")

        steps = [
            "1. Find the download button for your architecture (usually x86_64 / 64-bit)",
            "2. Download the ISO file",
            "3. Once downloaded, you can flash it using Rufus (rufus.ie)",
        ]
        for step in steps:
            tk.Label(info_inner, text=step, font=("Segoe UI", 8),
                     bg=WHITE, fg=TEXT, justify="left").pack(anchor="w", pady=1)

        tk.Label(info_inner, text="Tip: Rufus can also download ISOs and flash them in one step.",
                 font=("Segoe UI", 8, "italic"), bg=WHITE, fg=SUBTLE).pack(anchor="w", pady=(6, 0))

    def _open_unknown_in_browser(self, url):
        import webbrowser
        webbrowser.open(url)
        # Update button to show it was opened
        self.btn_next.config(text="Opened ✓", state="disabled", bg=SUCCESS)
        self.btn_back.config(state="normal", fg=TEXT, command=self.show_screen_1)



    def show_screen_3(self):
        self._clear_content()
        self._set_header("Choose Action", "What do you want to do with the ISO?")

        self.btn_back.config(state="normal", fg=TEXT, command=self.show_screen_2)
        self.btn_next.config(text="Start  →", command=self._screen3_next, state="normal")

        pad = tk.Frame(self.content, bg=BG)
        pad.pack(fill="both", expand=True, padx=28, pady=16)

        # Detect USB drives
        usb_drives = self._detect_usb_drives()
        usb_available = len(usb_drives) > 0

        self._action_var = tk.StringVar(value="download")

        def make_action_btn(value, label, desc, enabled=True):
            color = TEXT if enabled else SUBTLE
            rb = tk.Radiobutton(
                pad, variable=self._action_var, value=value,
                text=label, font=("Segoe UI", 10, "bold"),
                bg=BG, fg=color, activebackground=BG,
                state="normal" if enabled else "disabled",
                cursor="hand2" if enabled else "arrow"
            )
            rb.pack(anchor="w", pady=(8, 0))
            tk.Label(pad, text=desc, font=("Segoe UI", 8),
                     bg=BG, fg=color, padx=24).pack(anchor="w")

        make_action_btn("download", "⬇  Download ISO",
                        "Save the ISO file to your computer", enabled=True)

        make_action_btn("flash", "💾  Flash to USB",
                        f"{'Select a USB drive to flash directly' if usb_available else 'No USB drive detected — plug one in and restart'}",
                        enabled=usb_available)

        make_action_btn("both", "⬇ + 💾  Download & Flash",
                        "Download the ISO, then flash it to USB",
                        enabled=usb_available)

        if usb_available:
            tk.Label(pad, text=f"Detected drives: {', '.join(usb_drives)}",
                     font=("Segoe UI", 8, "italic"), bg=BG, fg=SUBTLE).pack(anchor="w", pady=(12, 0))
            self.usb_drive = usb_drives[0]

    def _detect_usb_drives(self):
        """Detect available USB/removable drives"""
        drives = []
        if sys.platform == "win32":
            import string
            import ctypes
            bitmask = ctypes.windll.kernel32.GetLogicalDrives()
            for letter in string.ascii_uppercase:
                if bitmask & 1:
                    drive = f"{letter}:\\"
                    if ctypes.windll.kernel32.GetDriveTypeW(drive) == 2:  # DRIVE_REMOVABLE
                        drives.append(drive)
                bitmask >>= 1
        else:
            # Linux: check /media or /mnt for removable
            for base in ["/media", "/mnt", "/run/media"]:
                if os.path.exists(base):
                    for d in os.listdir(base):
                        drives.append(os.path.join(base, d))
        return drives

    def _screen3_next(self):
        self.selected_action = self._action_var.get()

        if self.selected_action in ("download", "both"):
            # Ask where to save
            path = filedialog.askdirectory(title="Choose download folder")
            if not path:
                return
            self.save_path = path

        self.show_screen_4()

    # ══════════════════════════════════════════════════════════════════════════
    # SCREEN 4 — Progress
    # ══════════════════════════════════════════════════════════════════════════

    def show_screen_4(self):
        self._clear_content()

        action_labels = {
            "download": "Downloading ISO",
            "flash":    "Flashing to USB",
            "both":     "Downloading & Flashing"
        }
        self._set_header(action_labels.get(self.selected_action, "Working..."),
                         "Please wait — do not close this window")

        self.btn_back.config(state="disabled", fg=SUBTLE)
        self.btn_next.config(state="disabled", text="Please wait...")

        pad = tk.Frame(self.content, bg=BG)
        pad.pack(fill="both", expand=True, padx=28, pady=16)

        # Status label
        self.s4_status = tk.Label(pad, text="Preparing...", font=("Segoe UI", 9),
                                  bg=BG, fg=TEXT)
        self.s4_status.pack(anchor="w")

        # Main progress bar
        self.s4_progress = ttk.Progressbar(pad, length=460, mode="determinate")
        self.s4_progress.pack(fill="x", pady=(6, 8))

        # Extra info for flash mode
        if self.selected_action in ("flash", "both"):
            info_frame = tk.Frame(pad, bg=WHITE, relief="solid", bd=1)
            info_frame.pack(fill="x", pady=(12, 0))
            info_inner = tk.Frame(info_frame, bg=WHITE, padx=12, pady=8)
            info_inner.pack(fill="x")

            def info_row(label, var_name):
                row = tk.Frame(info_inner, bg=WHITE)
                row.pack(fill="x", pady=1)
                tk.Label(row, text=label, font=("Segoe UI", 8, "bold"),
                         bg=WHITE, fg=SUBTLE, width=14, anchor="w").pack(side="left")
                lbl = tk.Label(row, text="—", font=("Segoe UI", 8),
                               bg=WHITE, fg=TEXT, anchor="w")
                lbl.pack(side="left")
                setattr(self, var_name, lbl)

            info_row("Drive:", "s4_drive_lbl")
            info_row("Write speed:", "s4_speed_lbl")
            info_row("Time remaining:", "s4_eta_lbl")

            if self.usb_drive:
                self.s4_drive_lbl.config(text=self.usb_drive)

            # Big warning
            warn = tk.Frame(pad, bg=WARN_BG, relief="flat")
            warn.pack(fill="x", pady=(10, 0))
            tk.Frame(warn, bg=WARN_BORDER, height=2).pack(fill="x")
            tk.Label(warn, text="⚠  DO NOT REMOVE THE USB DRIVE",
                     font=("Segoe UI", 9, "bold"), bg=WARN_BG, fg="#7A4F00",
                     padx=10, pady=6).pack(anchor="w")

        # Log box
        self.s4_log = tk.Text(pad, height=4, font=("Consolas", 8),
                              bg="#1E1E1E", fg="#CCCCCC", relief="flat",
                              state="disabled", wrap="word")
        self.s4_log.pack(fill="x", pady=(12, 0))

        # Kick off the actual work in a thread
        self.after(200, self._start_work_thread)

    def _log(self, msg):
        self.s4_log.config(state="normal")
        self.s4_log.insert("end", f"  {msg}\n")
        self.s4_log.see("end")
        self.s4_log.config(state="disabled")

    def _update_progress(self, pct, status=None, speed=None, eta=None):
        self.s4_progress["value"] = pct
        if status:
            self.s4_status.config(text=status)
        if speed and hasattr(self, "s4_speed_lbl"):
            self.s4_speed_lbl.config(text=speed)
        if eta and hasattr(self, "s4_eta_lbl"):
            self.s4_eta_lbl.config(text=eta)

    def _start_work_thread(self):
        t = threading.Thread(target=self._do_work, daemon=True)
        t.start()

    def _do_work(self):
        """Real download + verify + flash logic."""
        import time

        os_key   = self.selected_os_key
        version  = self.selected_version
        arch     = self.selected_arch
        edition  = self.selected_edition
        language = self.selected_lang
        action   = self.selected_action

        os_name = OS_DATABASE.get(os_key, {}).get("display_name", "Unknown OS") if os_key else getattr(self, "_unknown_os_name", "Unknown OS")

        def log(msg):
            self.after(0, lambda m=msg: self._log(m))

        def progress(pct, status=None, speed=None, eta=None):
            self.after(0, lambda p=pct, s=status, sp=speed, e=eta:
                       self._update_progress(p, s, sp, e))

        def error(msg):
            self.after(0, lambda m=msg: self._show_error(m))

        # ── Resolve ISO URL ────────────────────────────────────────────────────
        log(f"OS: {os_name}  |  Version: {version}  |  Arch: {arch}")
        if language:
            log(f"Language: {language}  |  Edition: {edition}")

        iso_url  = None
        filename = None
        chk_url  = None
        chk_type = "sha256"

        try:
            if os_key is None:
                iso_url = getattr(self, "_unknown_iso_url", None)
                if not iso_url:
                    error("No ISO URL found. Please go back and search again.")
                    return
                filename = get_filename_from_url(iso_url)
                chk_url  = None
                chk_type = "sha256"
                log(f"Using searched ISO: {iso_url[:60]}{'...' if len(iso_url)>60 else ''}")
            elif is_windows_iso(os_key):
                log("Preparing Windows ISO download...")
                try:
                    iso_url, filename = get_windows_iso_url(
                        os_key, version, language or "English",
                        arch or "x86_64", edition or "Home/Pro",
                        log_cb=log
                    )
                    chk_url  = None
                    chk_type = "sha256"
                except WindowsISOError as e:
                    self.after(0, lambda err=e: self._show_windows_dialog(err))
                    return
            else:
                log("Resolving official mirror...")
                iso_url, chk_url, chk_type = build_iso_url(
                    os_key, version, arch, edition, language
                )
                filename = get_filename_from_url(iso_url)
                log(f"Mirror: {iso_url[:60]}{'...' if len(iso_url) > 60 else ''}")

        except Exception as e:
            error(f"Could not resolve ISO source:\n{e}")
            return

        # ── Download ───────────────────────────────────────────────────────────
        dest_dir  = self.save_path or os.path.expanduser("~/Downloads")
        filepath  = os.path.join(dest_dir, filename)
        self._iso_filepath  = filepath
        self._iso_chk_url   = chk_url
        self._iso_chk_type  = chk_type
        self._iso_filename   = filename

        download_done = threading.Event()
        download_ok   = [False]

        def on_progress(pct, speed_str, eta_str, downloaded, total):
            progress(pct, f"Downloading...  {pct:.0f}%", speed_str, eta_str)

        def on_log(msg):
            log(msg)

        def on_done(fp):
            download_ok[0] = True
            download_done.set()

        def on_error(msg):
            log(f"Download error: {msg}")
            download_done.set()

        if action in ("download", "both"):
            log(f"Starting download → {filename}")
            progress(0, "Starting download...")

            dl = ISODownload(
                url=iso_url,
                dest_dir=dest_dir,
                filename=filename,
                on_progress=on_progress,
                on_log=on_log,
                on_done=on_done,
                on_error=on_error,
            )
            self._active_download = dl
            dl.start()
            download_done.wait()   # block this thread (not the GUI thread) until done

            if not download_ok[0]:
                error("Download failed. Check your internet connection and try again.")
                return

            # ── Verify checksum ────────────────────────────────────────────────
            if chk_url:
                log("Verifying checksum...")
                progress(0, "Verifying integrity...")

                def verify_progress(pct):
                    progress(pct, f"Verifying... {pct:.0f}%")

                verified, msg = verify_iso(
                    filepath, chk_url, filename, chk_type,
                    progress_cb=verify_progress, log_cb=log
                )
                if verified is False:
                    error(
                        "Checksum verification FAILED.\n\n"
                        "The downloaded file may be corrupted or tampered with.\n"
                        "The file has been kept so you can inspect it, but we\n"
                        "recommend deleting it and trying again."
                    )
                    return
            else:
                log("⚠  No checksum available — skipping verification")

        elif action == "flash":
            # Flash-only: ISO must already exist or we need to download first
            # For now treat as needing a local file — user will have picked it
            # In a future update we'll add "browse for existing ISO" option
            log("Flash-only mode: downloading first then flashing...")
            # Recurse by switching action — simpler than duplicating code
            self.selected_action = "both"
            self._do_work()
            return

        # ── Flash to USB ───────────────────────────────────────────────────────
        if action in ("flash", "both") and self.usb_drive:
            log(f"Flashing {filename} → {self.usb_drive}")
            progress(0, "Flashing to USB...")

            flash_ok = self._flash_iso(filepath, self.usb_drive, progress, log)
            if not flash_ok:
                return

        self.after(0, self._work_done)

    def _flash_iso(self, iso_path, drive, progress_cb, log_cb):
        """
        Write ISO to USB drive using low-level block copy (dd-style).
        Returns True on success, False on failure.
        Shows Rufus recommendation if flashing is not possible.
        """
        import shutil

        if sys.platform == "win32":
            # On Windows, raw drive writing needs admin + specific APIs
            # Check if we have the privileges
            try:
                import ctypes
                is_admin = ctypes.windll.shell32.IsUserAnAdmin()
            except Exception:
                is_admin = False

            if not is_admin:
                self.after(0, lambda: self._show_rufus_dialog(
                    "ISOFlasher needs administrator privileges to flash USB drives on Windows.\n\n"
                    + get_rufus_recommendation("Run as Administrator, or use Rufus instead")
                ))
                return False

            return self._flash_win32(iso_path, drive, progress_cb, log_cb)

        else:
            # Linux: use dd
            return self._flash_linux(iso_path, drive, progress_cb, log_cb)

    def _flash_win32(self, iso_path, drive, progress_cb, log_cb):
        """Flash ISO to USB on Windows using raw disk write."""
        import struct

        drive_letter = drive.rstrip("\\")
        # Convert drive letter to physical disk number
        try:
            import ctypes
            import ctypes.wintypes

            # Open the volume to get disk number
            h_vol = ctypes.windll.kernel32.CreateFileW(
                f"\\\\.\\{drive_letter}",
                0xC0000000,  # GENERIC_READ | GENERIC_WRITE
                0x3,         # FILE_SHARE_READ | FILE_SHARE_WRITE
                None, 3, 0, None  # OPEN_EXISTING
            )

            if h_vol == -1:
                raise PermissionError("Cannot open drive. Run as Administrator.")

            # Get storage device number
            IOCTL_STORAGE_GET_DEVICE_NUMBER = 0x2D1080
            buf = ctypes.create_string_buffer(12)
            bytes_returned = ctypes.wintypes.DWORD()
            ctypes.windll.kernel32.DeviceIoControl(
                h_vol, IOCTL_STORAGE_GET_DEVICE_NUMBER,
                None, 0, buf, 12, ctypes.byref(bytes_returned), None
            )
            disk_num = struct.unpack_from("I", buf, 4)[0]
            ctypes.windll.kernel32.CloseHandle(h_vol)

            log_cb(f"Writing to PhysicalDrive{disk_num}...")

            # Open physical disk
            h_disk = ctypes.windll.kernel32.CreateFileW(
                f"\\\\.\\PhysicalDrive{disk_num}",
                0xC0000000,
                0x3,
                None, 3, 0, None
            )
            if h_disk == -1:
                raise PermissionError("Cannot open physical disk.")

            iso_size = os.path.getsize(iso_path)
            written  = 0
            CHUNK    = 1024 * 1024  # 1 MB

            with open(iso_path, "rb") as f:
                while True:
                    chunk = f.read(CHUNK)
                    if not chunk:
                        break
                    buf_write = ctypes.create_string_buffer(chunk)
                    bw = ctypes.wintypes.DWORD()
                    ctypes.windll.kernel32.WriteFile(h_disk, buf_write, len(chunk), ctypes.byref(bw), None)
                    written += bw.value
                    pct = written / iso_size * 100 if iso_size > 0 else 0
                    progress_cb(pct, f"Flashing... {pct:.0f}%")

            ctypes.windll.kernel32.CloseHandle(h_disk)
            log_cb("Flash complete ✓")
            return True

        except Exception as e:
            self.after(0, lambda err=str(e): self._show_rufus_dialog(
                f"Flashing failed: {err}\n\n" + get_rufus_recommendation()
            ))
            return False

    def _flash_linux(self, iso_path, drive, progress_cb, log_cb):
        """Flash ISO to USB on Linux using dd."""
        import subprocess

        try:
            iso_size = os.path.getsize(iso_path)
            log_cb(f"Running: dd if={iso_path} of={drive} bs=4M")

            proc = subprocess.Popen(
                ["dd", f"if={iso_path}", f"of={drive}", "bs=4M", "status=progress"],
                stderr=subprocess.PIPE, stdout=subprocess.PIPE
            )

            written = 0
            while proc.poll() is None:
                line = proc.stderr.readline().decode("utf-8", errors="ignore").strip()
                if line:
                    # dd outputs bytes written to stderr with status=progress
                    m = __import__("re").search(r"(\d+) bytes", line)
                    if m:
                        written = int(m.group(1))
                        pct = written / iso_size * 100 if iso_size > 0 else 0
                        progress_cb(pct, f"Flashing... {pct:.0f}%")

            if proc.returncode != 0:
                raise RuntimeError(f"dd exited with code {proc.returncode}")

            log_cb("Flash complete ✓")
            subprocess.run(["sync"], check=False)
            return True

        except FileNotFoundError:
            self.after(0, lambda: self._show_rufus_dialog(
                "dd not found on this system.\n\n" + get_rufus_recommendation("dd unavailable")
            ))
            return False
        except Exception as e:
            self.after(0, lambda err=str(e): self._show_rufus_dialog(
                f"Flash failed: {err}\n\n" + get_rufus_recommendation()
            ))
            return False

    def _show_windows_dialog(self, err):
        """
        Show a clean dialog explaining Windows ISO situation with two options:
        open Microsoft's page manually, or use Rufus.
        """
        win = tk.Toplevel(self)
        win.title("Windows ISO Download")
        win.geometry("460x300")
        win.resizable(False, False)
        win.configure(bg=BG)
        win.transient(self)
        win.grab_set()

        x = self.winfo_x() + (540 - 460) // 2
        y = self.winfo_y() + 60
        win.geometry(f"460x300+{x}+{y}")

        tk.Frame(win, bg=ACCENT, height=4).pack(fill="x")
        inner = tk.Frame(win, bg=BG, padx=20, pady=16)
        inner.pack(fill="both", expand=True)

        tk.Label(inner, text="Windows ISOs require a browser",
                 font=("Segoe UI", 11, "bold"), bg=BG, fg=TEXT).pack(anchor="w")

        msg = (
            "Microsoft blocks automated ISO downloads and requires an\n"
            "interactive browser session to generate a download link.\n\n"
            "You have two options:\n\n"
            "  1.  Open Microsoft's official page in your browser\n"
            "       (takes about 30 seconds — select edition & language,\n"
            "        then click the download button)\n\n"
            "  2.  Use Rufus — it handles Windows ISO downloads\n"
            "       automatically and can flash to USB too"
        )
        tk.Label(inner, text=msg, font=("Segoe UI", 9),
                 bg=BG, fg=TEXT, justify="left").pack(anchor="w", pady=(8, 12))

        btn_row = tk.Frame(inner, bg=BG)
        btn_row.pack(anchor="w")

        def go_microsoft():
            open_microsoft_page(err.os_key)
            win.destroy()

        def go_rufus():
            open_rufus()
            win.destroy()

        tk.Button(btn_row, text="Open Microsoft page →",
                  font=("Segoe UI", 9, "bold"), bg=ACCENT, fg=WHITE,
                  bd=0, padx=14, pady=5, cursor="hand2",
                  command=go_microsoft).pack(side="left", padx=(0, 8))

        tk.Button(btn_row, text="Open Rufus →",
                  font=("Segoe UI", 9), bg=BG, fg=TEXT,
                  bd=1, padx=14, pady=5, cursor="hand2",
                  command=go_rufus).pack(side="left", padx=(0, 8))

        tk.Button(btn_row, text="Cancel",
                  font=("Segoe UI", 9), bg=BG, fg=SUBTLE,
                  bd=0, padx=8, pady=5, cursor="hand2",
                  command=win.destroy).pack(side="left")

        self.btn_back.config(state="normal", fg=TEXT, command=self.show_screen_1)
        self.btn_next.config(state="disabled", text="Cancelled")

    def _show_error(self, msg):
        """Show a non-fatal error on screen 4 and re-enable Back button."""
        self._log(f"ERROR: {msg}")
        self.s4_status.config(text="Failed — see log below", fg=ERROR_COLOR)
        self.btn_back.config(state="normal", fg=TEXT, command=self.show_screen_1)
        self.btn_next.config(state="disabled", text="Failed")

    def _show_rufus_dialog(self, msg):
        """Show Rufus recommendation popup."""
        win = tk.Toplevel(self)
        win.title("Flashing unavailable")
        win.geometry("440x260")
        win.resizable(False, False)
        win.configure(bg=BG)
        win.transient(self)
        win.grab_set()

        x = self.winfo_x() + (540 - 440) // 2
        y = self.winfo_y() + 80
        win.geometry(f"440x260+{x}+{y}")

        tk.Frame(win, bg=WARN_BORDER, height=4).pack(fill="x")
        inner = tk.Frame(win, bg=BG, padx=20, pady=16)
        inner.pack(fill="both", expand=True)

        tk.Label(inner, text="⚠  Cannot flash directly",
                 font=("Segoe UI", 11, "bold"), bg=BG, fg=TEXT).pack(anchor="w")

        tk.Label(inner, text=msg, font=("Segoe UI", 8), bg=BG, fg=TEXT,
                 wraplength=390, justify="left").pack(anchor="w", pady=8)

        def open_rufus():
            import webbrowser
            webbrowser.open("https://rufus.ie")

        btn_row = tk.Frame(inner, bg=BG)
        btn_row.pack(anchor="e")

        tk.Button(btn_row, text="Open rufus.ie", font=("Segoe UI", 9),
                  bg=ACCENT, fg=WHITE, bd=0, padx=14, pady=4,
                  command=open_rufus, cursor="hand2").pack(side="left", padx=(0, 8))
        tk.Button(btn_row, text="Close", font=("Segoe UI", 9),
                  bg=BG, fg=TEXT, bd=1, padx=14, pady=4,
                  command=win.destroy, cursor="hand2").pack(side="left")

        self.btn_back.config(state="normal", fg=TEXT, command=self.show_screen_1)
        self.btn_next.config(state="disabled", text="Failed")

    def _work_done(self):
        self._update_progress(100, "Complete!")
        self._log("All done! Your ISO is ready.")
        self.btn_next.config(
            state="normal", text="Finish", bg=SUCCESS,
            command=self.destroy
        )
        self.btn_back.config(state="normal", fg=TEXT,
                              command=self.show_screen_1)


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = ISOFlasher()
    app.mainloop()
