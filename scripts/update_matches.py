#!/usr/bin/env python3
"""Scheduled match review, runs on GitHub Actions (not on anyone's machine).

Fixtures/times come from TheSportsDB (https://www.thesportsdb.com/documentation).
The documented free key is used unless a THESPORTSDB_API_KEY secret is set;
free limits: 30 requests/minute and limited results, community-sourced data.

The broadcast channel is written ONLY when the match is found in the official
guide of the rights holder for that tournament (beIN SPORTS / ON Sport / SSC).
Otherwise channelIds stays empty and broadcastSource says unverified.
Nothing is invented. On any source failure the current data is left untouched
and meta.version is never lowered; it rises only on a real change.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
CAIRO = ZoneInfo("Africa/Cairo")
KEY = os.environ.get("THESPORTSDB_API_KEY") or "123"  # documented free key

# league id (TheSportsDB) -> (tournament_ar, tournament_en, official guide name,
#                             official guide URL, channel-name -> existing channelId)
LEAGUES = {
    "4829": ("الدوري المصري", "Egyptian Premier League", "ON Sport",
             "https://www.onsport.com/", {"ON Sport": "on-sport", "ON Sport 2": "on-sport-2"}),
    "4328": ("الدوري الإنجليزي", "Premier League", "beIN SPORTS",
             "https://www.beinsports.com/en-mena/tv-guide",
             {"beIN SPORTS 1": "bein-sports-1", "beIN SPORTS 2": "bein-sports-2"}),
    "4335": ("الدوري الإسباني", "La Liga", "beIN SPORTS",
             "https://www.beinsports.com/en-mena/tv-guide",
             {"beIN SPORTS 1": "bein-sports-1", "beIN SPORTS 2": "bein-sports-2"}),
    "4331": ("الدوري الألماني", "Bundesliga", "beIN SPORTS",
             "https://www.beinsports.com/en-mena/tv-guide",
             {"beIN SPORTS 1": "bein-sports-1", "beIN SPORTS 2": "bein-sports-2"}),
    "4332": ("الدوري الإيطالي", "Serie A", "beIN SPORTS",
             "https://www.beinsports.com/en-mena/tv-guide",
             {"beIN SPORTS 1": "bein-sports-1", "beIN SPORTS 2": "bein-sports-2"}),
    "4334": ("الدوري الفرنسي", "Ligue 1", "beIN SPORTS",
             "https://www.beinsports.com/en-mena/tv-guide",
             {"beIN SPORTS 1": "bein-sports-1", "beIN SPORTS 2": "bein-sports-2"}),
    "4668": ("الدوري السعودي", "Saudi Pro League", "SSC",
             "https://ssc.sports/", {"SSC Sports 1": "ssc-sports-1"}),
}

TEAM_AR = {
    "Al Ahly": "الأهلي", "Zamalek": "الزمالك", "Pyramids": "بيراميدز",
    "Al Masry": "المصري", "Real Madrid": "ريال مدريد", "Barcelona": "برشلونة",
    "Liverpool": "ليفربول", "Manchester City": "مانشستر سيتي",
    "Arsenal": "أرسنال", "Chelsea": "تشيلسي", "Manchester United": "مانشستر يونايتد",
    "Al Hilal": "الهلال", "Al Nassr": "النصر", "Al Ittihad": "الاتحاد",
    "Bayern Munich": "بايرن ميونخ", "Borussia Dortmund": "بوروسيا دورتموند",
    "Inter": "إنتر", "Juventus": "يوفنتوس", "AC Milan": "ميلان",
    "Paris Saint-Germain": "باريس سان جيرمان",
}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "SatKoora-data-bot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def guide_text(url, cache):
    if url not in cache:
        try:
            html = fetch(url)
            cache[url] = re.sub(r"<[^>]+>", " ", html)
        except Exception as e:  # guide unreachable: unverified, never invented
            print(f"guide fetch failed {url}: {e}", file=sys.stderr)
            cache[url] = ""
    return cache[url]


def broadcast_for(home, away, guide_name, guide_url, channel_map, cache, today):
    """Return (channelIds, source_ar, source_en) from the official guide only."""
    text = guide_text(guide_url, cache)
    if text and home.lower() in text.lower() and away.lower() in text.lower():
        for name, cid in channel_map.items():
            if name.lower() in text.lower():
                return ([cid],
                        f"دليل {guide_name} الرسمي ({guide_url})، رُوجع {today}",
                        f"Official {guide_name} guide ({guide_url}), checked {today}")
    return ([],
            f"غير مؤكد: لم تظهر المباراة في دليل {guide_name} الرسمي عند مراجعة {today}",
            f"Unverified: match not found in the official {guide_name} guide when checked {today}")


def main() -> int:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    now = datetime.now(CAIRO)
    today = now.date().isoformat()
    horizon = now + timedelta(days=14)
    cache = {}
    new_matches, leagues_ok = [], 0
    for league_id, (tour_ar, tour_en, guide_name, guide_url, channel_map) in LEAGUES.items():
        try:
            payload = json.loads(fetch(
                f"https://www.thesportsdb.com/api/v1/json/{KEY}/eventsnextleague.php?id={league_id}"))
            events = payload.get("events") or []
        except Exception as e:
            print(f"league {league_id} fetch failed: {e}", file=sys.stderr)
            continue
        leagues_ok += 1
        for ev in events:
            home, away = ev.get("strHomeTeam"), ev.get("strAwayTeam")
            stamp = ev.get("strTimestamp") or (
                f"{ev.get('dateEvent')}T{ev.get('strTime') or '00:00:00'}")
            if not home or not away or not stamp:
                continue
            try:
                kickoff_utc = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if kickoff_utc.tzinfo is None:
                    kickoff_utc = kickoff_utc.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            kickoff = kickoff_utc.astimezone(CAIRO)
            if not (now - timedelta(hours=3) <= kickoff <= horizon):
                continue
            channel_ids, src_ar, src_en = broadcast_for(
                home, away, guide_name, guide_url, channel_map, cache, today)
            new_matches.append({
                "id": f"tsdb-{ev.get('idEvent')}",
                "home_ar": TEAM_AR.get(home, home), "home_en": home,
                "away_ar": TEAM_AR.get(away, away), "away_en": away,
                "tournament_ar": tour_ar, "tournament_en": tour_en,
                "kickoff": kickoff.isoformat(),
                "channelIds": channel_ids,
                "broadcastSource_ar": src_ar, "broadcastSource_en": src_en,
            })
    # Safety: never wipe current matches on a weak/failed source run.
    if leagues_ok < 3 or len(new_matches) < 5:
        print(f"keeping current matches: leagues_ok={leagues_ok} fetched={len(new_matches)}")
        return 0
    new_matches.sort(key=lambda m: m["kickoff"])
    new_matches = new_matches[:30]
    if new_matches == data.get("matches"):
        print("matches unchanged")
        return 0
    data["matches"] = new_matches
    data["meta"]["version"] += 1
    data["meta"]["updatedAt"] = now.isoformat(timespec="seconds")
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"matches updated: {len(new_matches)}, data version {data['meta']['version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
