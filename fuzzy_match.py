"""
Fuzzy matching for OS name input
"""
import re
from thefuzz import fuzz, process
from os_database import OS_DATABASE, ALL_OS_NAMES


def normalize(text):
    """Lowercase and strip extra spaces"""
    return text.lower().strip()


def parse_input(user_input):
    """
    Parse user input to extract OS name and optional version.
    Returns: (os_key, version_hint, match_type)
    match_type: 'exact', 'fuzzy', 'unknown'
    """
    raw = normalize(user_input)

    # Try exact match first
    if raw in OS_DATABASE:
        return raw, None, "exact"

    # Try to split off a version number
    # e.g. "ubuntu 22.04" -> ("ubuntu", "22.04")
    version_pattern = r'(\d+[\.\d]+(?:\s*lts)?)'
    version_match = re.search(version_pattern, raw, re.IGNORECASE)
    version_hint = None
    os_part = raw

    if version_match:
        version_hint = version_match.group(1).strip()
        os_part = raw.replace(version_hint, "").strip()

    # Try exact match on os_part
    if os_part in OS_DATABASE:
        return os_part, version_hint, "exact"

    # Try fuzzy match on full input and os_part
    candidates = ALL_OS_NAMES
    best_full = process.extractOne(raw, candidates, scorer=fuzz.token_sort_ratio)
    best_part = process.extractOne(os_part, candidates, scorer=fuzz.token_sort_ratio) if os_part != raw else None

    # Pick the better score
    best = best_full
    if best_part and best_part[1] > best_full[1]:
        best = best_part

    if best and best[1] >= 70:
        return best[0], version_hint, "fuzzy"

    # No match found
    return None, None, "unknown"


def get_suggestions(user_input, limit=3):
    """Get top fuzzy suggestions for unknown input"""
    raw = normalize(user_input)
    results = process.extract(raw, ALL_OS_NAMES, scorer=fuzz.token_sort_ratio, limit=limit)
    # Filter out duplicates (we have aliases like 'arch' and 'arch linux')
    seen_display = set()
    unique = []
    for name, score in results:
        display = OS_DATABASE[name]["display_name"]
        if display not in seen_display and score > 30:
            seen_display.add(display)
            unique.append((name, display, score))
    return unique


def validate_version(os_key, version_hint):
    """
    Check if version_hint matches any known version for this OS.
    Returns matched version string or None.
    """
    if not version_hint:
        return None
    os_data = OS_DATABASE.get(os_key, {})
    versions = os_data.get("versions", [])
    # Try exact match
    for v in versions:
        if version_hint.lower() in v.lower() or v.lower() in version_hint.lower():
            return v
    return None


if __name__ == "__main__":
    # Quick test
    tests = ["ubuntu", "Ubntu", "ubuntu 22.04", "windows 11", "arch", "UbnicornOS", "kali", "debain"]
    for t in tests:
        key, ver, match_type = parse_input(t)
        if match_type == "exact":
            print(f"'{t}' -> EXACT: {OS_DATABASE[key]['display_name']} | version hint: {ver}")
        elif match_type == "fuzzy":
            print(f"'{t}' -> FUZZY: Did you mean {OS_DATABASE[key]['display_name']}? | version hint: {ver}")
        else:
            suggestions = get_suggestions(t)
            print(f"'{t}' -> UNKNOWN | suggestions: {[s[1] for s in suggestions]}")
