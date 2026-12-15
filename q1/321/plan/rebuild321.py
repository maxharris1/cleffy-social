"""Rebuild q1/queue.json from No. 76 (Dec 21, 2026) in the 3:2:1 pattern.
Rows alternate score/instrument/score and instrument/score/painting. Nos. before 76 stay as they are.
python3 rebuild321.py <repo> <plan.json>
plan.json: {"art_keep": [keys], "instruments": [keys of existing art entries that are instruments],
            "as_score": [keys of existing art entries counted as manuscripts],
            "new": [queue-ready entries for new items], "music": {key: music}}"""
import json, sys, datetime as dt, re, collections
R, P = sys.argv[1], json.load(open(sys.argv[2]))
q = json.load(open(f"{R}/q1/queue.json"))
N0, D0 = P.get("n0", 76), dt.date.fromisoformat(P.get("d0", "2026-12-21"))
keep = [e for e in q if e["n"] < N0]
rest = [e for e in q if e["n"] >= N0] + P["new"]
for e in rest:
    if e["key"] in P.get("date_hint", {}): e["date_hint"] = P["date_hint"][e["key"]]
def cat(e):
    if e["key"] in P["instruments"] or e.get("kind") == "instrument": return "i"
    if e["key"] in P["as_score"] or e.get("kind") == "score": return "s"
    return "a"
pools = {"s": [], "i": [], "a": []}
for e in rest: pools[cat(e)].append(e)
art_keep = set(P["art_keep"])
later = [e for e in pools["a"] if e["key"] not in art_keep]           # paintings moved past Feb 20
pools["a"] = [e for e in pools["a"] if e["key"] in art_keep]
PAT = [["s", "i", "s"], ["i", "s", "a"]]
ndays = P.get("ndays", 62)
slots = [(d, s, PAT[d % 2][s]) for d in range(ndays) for s in range(3)]
need = collections.Counter(c for _, _, c in slots)
print("need", dict(need), "have", {k: len(v) for k, v in pools.items()}, "moved later", len(later))
grid = {}
def who(e):
    c = e.get("credit", "")
    return re.split(r"[,·(]", c)[0].strip().split()[-1].lower() if c else e["key"].split("-")[0]
placed = set()
# 0. pinned items (an approved batch) take the first slots in order
byk = {e["key"]: e for c in pools for e in pools[c]}
for i, k in enumerate(P.get("pin", [])):
    d, s_, c = slots[i]; e = byk[k]
    assert cat(e) == c, (k, c)
    grid[(d, s_)] = e; placed.add(k); e["off"] = None
# 1. dated items: nearest free slot of their category within 3 days
dated = sorted([e for c in pools for e in pools[c] if e.get("date_hint") and e["key"] not in placed], key=lambda e: e["date_hint"])
for e in dated:
    d = (dt.date.fromisoformat(e["date_hint"]) - D0).days
    c = cat(e)
    for off in (0, -1, 1, -2, 2, -3, 3):
        cand = [(dd, s) for (dd, s, cc) in slots if dd == d + off and cc == c and (dd, s) not in grid]
        if cand:
            grid[cand[0]] = e; placed.add(e["key"]); e["off"] = off; break
# 2. the rest, keeping each category's order, avoiding the same name within 4 days
for c in ("s", "i", "a"):
    todo = [e for e in pools[c] if e["key"] not in placed]
    for (d, s, cc) in slots:
        if cc != c or (d, s) in grid or not todo: continue
        near = {who(grid[k]) for k in grid if abs(k[0] - d) <= 4}
        pick = next((e for e in todo if who(e) not in near), todo[0])
        todo.remove(pick); grid[(d, s)] = pick; pick["off"] = None
    if todo: print(c, "left over:", [e["key"] for e in todo]); later = todo + later if c == "a" else later + todo
out = list(keep)
n = N0
for (d, s, c) in slots:
    e = grid.get((d, s))
    if not e:
        e = later.pop(0) if later else None
        print("EMPTY", D0 + dt.timedelta(d), s, c, "-> filled with", e and e["key"])
        if not e: continue
    out.append(dict(e))
    n += 1
for e in later: out.append(dict(e))
for a, b in P.get("swap", []):
    ia = next(i for i, e in enumerate(out) if e["key"] == a); ib = next(i for i, e in enumerate(out) if e["key"] == b)
    out[ia], out[ib] = out[ib], out[ia]
for k, e in enumerate(out[len(keep):]):
    n = N0 + k; d = k // 3
    e.update(n=n, no=n, dark=(n % 2 == 0), date=(D0 + dt.timedelta(d)).isoformat(), time=["08:00", "12:30", "19:00"][k % 3],
             key_file=f"c{n}-{e['key']}", video=f"reels/c{n}-{e['key']}.mp4", release="q1-reels")
    if e["key"] in P["music"]: e["music"] = P["music"][e["key"]]
    e.update(P.get("fix", {}).get(e["key"], {}))
    e["kind"] = {"s": "score", "i": "instrument", "a": "art"}[cat(e)]
    e.pop("rebuild", None)
json.dump(out, open(f"{R}/q1/queue.json", "w"), indent=1, ensure_ascii=False)
print("queue", out[0]["n"], "->", out[-1]["n"], out[-1]["date"])
