# ISOFlasher

A straightforward tool for finding, downloading, and flashing (currently does not work) OS ISOs. Type an OS name, pick your options, and get it on a USB, no manual mirror hunting or checksum verification required.

## Features

- **14 supported OSes** with verified direct download links and automatic SHA256 verification
- **Fuzzy search** — typos and close matches are handled automatically ("Ubntu" → Ubuntu)
- **Unknown OS support** — uses Groq (not Grok!) AI to find the official download page for any OS not on the list
- **Windows ISOs** — redirects to Microsoft's official download page since Microsoft blocks automated downloads
- Recommends Rufus when flashing isn't possible

## Supported OSes

| OS | Versions |
|---|---|
| Ubuntu | 24.04.2 LTS, 22.04.5 LTS, 20.04.6 LTS |
| Debian | 13.4.0, 12.12.0 |
| Fedora | 43, 42 |
| Arch Linux | Latest |
| Linux Mint | 22.1, 21.3 |
| Kali Linux | 2026.1, 2025.4, 2025.3 |
| Manjaro | 24.2.1 |
| Alpine Linux | 3.21.3, 3.20.7 |
| openSUSE | Leap 15.6, Tumbleweed |
| Pop!_OS | 22.04 LTS |
| Tails | 6.14.1, 6.13 |
| ReactOS | 0.4.15 |
| Windows 11 | 23H2, 22H2 |
| Windows 10 | 22H2 |

Any OS not on this list can still be found using the built-in search.

## Download

Grab the latest `ISOFlasher.exe` from the [Releases](../../releases) page. No installation or Python required.

### ⚠️ Antivirus false positives

Some antivirus tools may flag ISOFlasher as suspicious. This is a well-known issue with executables built using PyInstaller, the way it bundles Python into a single file looks similar to malware to heuristic scanners, even when the code is completely safe.

The full source code is available in this repository so you can read exactly what it does. You can also build it yourself. See below.

## Groq API Key (optional)

ISOFlasher uses [Groq](https://console.groq.com) (not Grok!) to find download pages for OSes that aren't in the built-in list. A Groq API key is free and takes about 30 seconds to get.

Without a key, the app falls back to web search, which is less reliable.

Once you have a key, paste it into **Settings** inside the app.

## Building from source

Requires Python 3.10+.

```bash
git clone https://github.com/emanuelmancool/ISOFlasher
cd ISOFlasher
pip install -r requirements.txt
```

To run without building:
```bash
python main.py
```

To build the exe (Windows):
```
build.bat
```

Output will be in `dist\ISOFlasher.exe`.

## Notes

- USB flashing is currently not working reliably and should not be used, use Rufus (rufus.ie) instead for flashing ISOs to USB
- Windows ISOs cannot be downloaded automatically due to Microsoft's restrictions, the app will open the official Microsoft download page instead
- For unknown OSes, ISOFlasher finds the download page and opens it in your browser, it does not attempt to download directly since the link may not be a direct ISO file
- Built with AI assistance

## License

MIT
