"""Rewrite the q1 part of posts.json from q1/queue.json for Nos. >= FROM (default 76).
Captions and titles are carried over by item key from the current posts.json, or taken from a
queue entry's own "caption"/"title" fields. Items with no caption are left out and listed.
python3 tools/posts_from_queue.py [FROM]"""
import json, re, sys
from datetime import datetime
from zoneinfo import ZoneInfo
FROM = int(sys.argv[1]) if len(sys.argv) > 1 else 76
ET = ZoneInfo("America/New_York")
posts = json.load(open("posts.json", encoding="utf-8"))
q = json.load(open("q1/queue.json", encoding="utf-8"))
bykey = {re.sub(r"^reels/[a-z]?\d+-", "", p["video"])[:-4]: p for p in posts if p["n"] >= 1000}
keep = [p for p in posts if p["n"] < 1000 + FROM]
new, missing = [], []
for e in q:
    if e["n"] < FROM: continue
    old = bykey.get(e["key"], {})
    cap, title = e.get("caption") or old.get("caption"), e.get("title") or old.get("title")
    if not cap or not title: missing.append(e["key"]); continue
    when = datetime.fromisoformat(f"{e['date']}T{e['time']}").replace(tzinfo=ET)
    new.append({"n": 1000 + e["n"], "music_n": e["n"], "title": title, "when_et": when.isoformat(),
                "video": e["video"], "release": e["release"], "end_card": True,
                "audio_search": (e.get("music") or {}).get("title", ""), "caption": cap})
json.dump(keep + new, open("posts.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"kept {len(keep)}, wrote {len(new)} from No. {FROM}; no caption yet: {len(missing)}")
if missing: print(" ", ", ".join(missing))
