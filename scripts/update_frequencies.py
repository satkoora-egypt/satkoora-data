#!/usr/bin/env python3
"""Scheduled frequency review, runs on GitHub Actions (not on anyone's machine).

Reviews only the LyngSat mux pages already recorded in meta.sources.
Conservative by design: frequency values are never rewritten by guessing.
A channel is marked verified again only when it is found by name on its
recorded mux page; it is marked unverified only when the page loaded fully,
the mux header matches, most sibling channels were found, and this channel
is absent. Any fetch/parse failure leaves the current data untouched.
meta.version rises only on a real change and never decreases.
"""
import json
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
CAIRO = ZoneInfo("Africa/Cairo")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "SatKoora-data-bot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def page_text(html):
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text)


def main() -> int:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    today = datetime.now(CAIRO).date().isoformat()
    sources = [s for s in data["meta"].get("sources", [])
               if "lyngsat.com/muxes/" in s.get("url", "")]
    if not sources:
        print("no LyngSat mux sources recorded; nothing to review")
        return 0
    changed = False
    for source in sources:
        url = source["url"]
        m = re.search(r"_(\d+)-([HV])\.html", url)
        if not m:
            continue
        freq, pol = int(m.group(1)), m.group(2)
        siblings = [c for c in data["channels"]
                    if c.get("frequency") == freq and c.get("polarization") == pol]
        if not siblings:
            continue
        try:
            text = page_text(fetch(url))
        except Exception as e:
            print(f"fetch failed {url}: {e}", file=sys.stderr)
            continue  # failure never touches current data
        if len(text) < 5000 or str(freq) not in text:
            print(f"page looks incomplete, skipping {url}", file=sys.stderr)
            continue
        found = {c["id"]: (c["name_en"].lower() in text.lower()) for c in siblings}
        found_count = sum(found.values())
        for c in siblings:
            if found[c["id"]] and not c.get("verified"):
                c["verified"] = True
                c["verifiedAt"] = today
                c["dataUpdatedAt"] = today
                changed = True
                print(f"re-verified {c['id']} on {freq} {pol} via {url}")
            elif (not found[c["id"]] and c.get("verified")
                    and found_count >= max(1, len(siblings) // 2)):
                c["verified"] = False
                c["verifiedAt"] = today
                c["dataUpdatedAt"] = today
                changed = True
                print(f"marked unverified {c['id']}: absent from {url}")
    if not changed:
        print("frequencies unchanged")
        return 0
    data["meta"]["version"] += 1
    data["meta"]["updatedAt"] = datetime.now(CAIRO).isoformat(timespec="seconds")
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"frequencies updated, data version {data['meta']['version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
