#!/usr/bin/env python3
"""Validate data.json before any automated commit. Exit non-zero on any problem."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = ("key", "code", "cw", "biss")


def main() -> int:
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    meta = data["meta"]
    assert isinstance(meta["version"], int) and meta["version"] >= 0
    assert meta.get("updateUrl", "").startswith("https://"), "updateUrl must be https"
    sat_ids = [s["id"] for s in data["satellites"]]
    chan_ids = [c["id"] for c in data["channels"]]
    assert len(sat_ids) == len(set(sat_ids)), "duplicate satellite id"
    assert len(chan_ids) == len(set(chan_ids)), "duplicate channel id"
    for c in data["channels"]:
        assert c["satelliteId"] in sat_ids, f"bad satelliteId {c['id']}"
        for k in c:
            lk = k.lower()
            assert not any(f in lk for f in FORBIDDEN), f"forbidden field {k} in {c['id']}"
        if c.get("frequency") is not None:
            assert 3000 <= c["frequency"] <= 13000, f"frequency {c['id']}"
        if c.get("polarization") is not None:
            assert c["polarization"] in ("H", "V"), f"polarization {c['id']}"
        if c.get("symbolRate") is not None:
            assert c["symbolRate"] > 0, f"symbolRate {c['id']}"
        enc_type = c.get("encryptionType", "Other" if c.get("encrypted")  else "Free")
        assert enc_type in ("Free", "BISS", "PowerVu", "Other"), f"encryptionType {c['id']}"
        assert c.get("encrypted")!= (enc_type == "Free"), f"encryption mismatch {c['id']}"
    match_ids = [m["id"] for m in data["matches"]]
    assert len(match_ids) == len(set(match_ids)), "duplicate match id"
    for m in data["matches"]:
        assert m["kickoff"], f"kickoff {m['id']}"
        for cid in m.get("channelIds", []):
            assert cid in chan_ids, f"bad channelId {cid} in {m['id']}"
        assert m.get("broadcastSource_ar"), f"broadcastSource_ar {m['id']}"
        assert m.get("broadcastSource_en"), f"broadcastSource_en {m['id']}"
    news_ids = [n["id"] for n in data["news"]]
    assert len(news_ids) == len(set(news_ids)), "duplicate news id"
    print(f"OK data version {meta['version']}: {len(sat_ids)} satellites, "
          f"{len(chan_ids)} channels, {len(match_ids)} matches, {len(news_ids)} news")
    return 0


if __name__ == "__main__":
    sys.exit(main())
