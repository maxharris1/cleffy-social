"""check321: verify candidate Reel items on Commons and find matching recordings (GitHub Actions only).
Inputs  q1/321/new.json (items), q1/321/audio_targets.json {label: [queries]}, q1/321/image_queries.json
Output  /tmp/out: images.json, search.json, audio.json, thumbs/*.jpg  (uploaded as a workflow artifact)"""
import json, os, re, time, threading, concurrent.futures as cf
from queue_tools import get, clean, S, vinfo, fetch_local, measure, is_clean, OK_LIC_BUILD

OUT = "/tmp/out"
os.makedirs(f"{OUT}/thumbs", exist_ok=True)
os.makedirs(f"{OUT}/search", exist_ok=True)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def iinfo(pages, width):
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [None])[0]
        if not ii: continue
        em = ii.get("extmetadata", {})
        out.append({"title": p["title"], "w": ii.get("width"), "h": ii.get("height"), "mime": ii.get("mime"),
                    "license": clean(em.get("LicenseShortName", {}).get("value")),
                    "artist": clean(em.get("Artist", {}).get("value"))[:150],
                    "credit": clean(em.get("Credit", {}).get("value"))[:200],
                    "desc": clean(em.get("ImageDescription", {}).get("value"))[:600],
                    "date": clean(em.get("DateTimeOriginal", {}).get("value"))[:60],
                    "cats": clean(em.get("Categories", {}).get("value"))[:400],
                    "thumb": ii.get("thumburl"), "idx": p.get("index", 0)})
    return sorted(out, key=lambda x: x["idx"])


def thumb(url, dst):
    if not url: return False
    for a in range(4):
        try:
            r = S.get(url, timeout=60)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                open(dst, "wb").write(r.content); return True
            if r.status_code == 429: time.sleep(min(90, int(r.headers.get("retry-after", "20") or 20)))
        except Exception: pass
        time.sleep(2 + 4 * a)
    return False


IP = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata"}


def images():
    items = json.load(open("q1/321/new.json"))
    res = {}
    for it in items:
        key, f = it["key"], it["commons_file"]
        r = get({"action": "query", "titles": f, **IP, "iiurlwidth": 500})
        got = iinfo(r.get("query", {}).get("pages", {}).values(), 500)
        alts = []
        if not got:
            stem = re.sub(r"^File:|\.(jpe?g|png|tiff?)$", "", f, flags=re.I)
            ids = re.findall(r"(?:DP|DT|MI|midp|MUS|BK-)[\w.-]+", stem)
            qs = ([f'"{i}"' for i in ids] if ids else []) + [stem]
            for q in qs:
                r = get({"action": "query", "generator": "search", "gsrnamespace": 6, "gsrsearch": q, "gsrlimit": 6, **IP, "iiurlwidth": 500})
                alts = iinfo(r.get("query", {}).get("pages", {}).values(), 500)
                if alts: break
        res[key] = {"file": f, "found": got[0] if got else None, "alts": alts}
        if got: thumb(got[0]["thumb"], f"{OUT}/thumbs/{key}.jpg")
        for i, a in enumerate(alts[:4]): thumb(a["thumb"], f"{OUT}/thumbs/{key}__alt{i}.jpg")
        print(("OK  " if got else "MISS") + f" {key}: {got[0]['w'] if got else ''}x{got[0]['h'] if got else ''} {got[0]['license'] if got else ''} alts={len(alts)}")
        time.sleep(0.7)
    json.dump(res, open(f"{OUT}/images.json", "w"), indent=1, ensure_ascii=False)


def search():
    Q = json.load(open("q1/321/image_queries.json"))
    res = {}
    for kind, qs in Q.items():
        for q in qs:
            r = get({"action": "query", "generator": "search", "gsrnamespace": 6, "gsrsearch": f"{q} filetype:bitmap",
                     "gsrlimit": 15, **IP, "iiurlwidth": 330})
            hits = [h for h in iinfo(r.get("query", {}).get("pages", {}).values(), 330) if (h["w"] or 0) >= 1000]
            res[q] = {"kind": kind, "hits": hits}
            for i, h in enumerate(hits):
                h["thumbfile"] = f"search/{slug(q)}__{i}.jpg"
                thumb(h["thumb"], f"{OUT}/{h['thumbfile']}")
                time.sleep(0.3)
            print(f"{q}: {len(hits)}")
            json.dump(res, open(f"{OUT}/search.json", "w"), indent=1, ensure_ascii=False)


def audio(budget):
    T = json.load(open("q1/321/audio_targets.json"))
    items = {it["key"]: it for it in json.load(open("q1/321/new.json"))}
    pool = json.load(open("q1/pool.json"))
    qhits, res = {}, {}
    for key, qs in T.items():
        titles = []
        ac = (items.get(key) or {}).get("audio_commons")
        if ac: titles.append(ac)
        for q in qs:
            if q not in qhits:
                for k in range(5):
                    r = get({"action": "query", "generator": "search", "gsrnamespace": 6, "gsrsearch": f"{q} filemime:audio -intitle:LL-Q", "gsrlimit": 12})
                    if "query" in r or not (r.get("error") or r.get("warnings")): break
                    print(f"  retry {q!r}: {json.dumps(r.get('error') or r.get('warnings'))[:200]}", flush=True)
                    time.sleep(20 * (k + 1))
                if not (r.get("query") or {}).get("pages"):
                    time.sleep(4)
                    r = get({"action": "query", "generator": "search", "gsrnamespace": 6, "gsrsearch": f"{q} filetype:audio -intitle:LL-Q", "gsrlimit": 12})
                qhits[q] = [p["title"] for p in sorted((r.get("query", {}).get("pages", {}) or {}).values(), key=lambda p: p.get("index", 0))
                            if not re.search(r"\.(mid|midi)$", p["title"], re.I)]
                print(f"search {q!r}: {len(qhits[q])}" + ("" if r else " (no answer)"), flush=True)
                time.sleep(4)
            titles += qhits[q]
        res[key] = list(dict.fromkeys(titles))
    allt = list(dict.fromkeys(t for v in res.values() for t in v))
    info = {}
    for i in range(0, len(allt), 40):
        info.update(vinfo(allt[i:i + 40])); time.sleep(0.5)
    meas = {t: pool[t] for t in allt if t in pool and pool[t].get("m") is not None}
    todo = [t for t in allt if t not in meas and t in info and OK_LIC_BUILD.search(info[t]["license"])]
    print(f"{len(allt)} recordings, {len(meas)} already measured, {len(todo)} to measure")
    t0 = time.time(); lock = threading.Lock()

    def one(t):
        if time.time() - t0 > budget: return
        v = info[t]; dst = f"/tmp/a-{abs(hash(t))}.audio"
        try:
            if not fetch_local(v["listen"], dst): m = None
            else:
                m = measure(dst)
                if m and not is_clean(m) and m["secs"] >= 14.5:
                    m2 = measure(dst, start=30)
                    if m2 and is_clean(m2): m = {**m2, "start": 30}
        except Exception as ex:
            print("ERR", t, ex); m = None
        if os.path.exists(dst): os.remove(dst)
        with lock:
            meas[t] = {**v, "m": m, "clean": bool(m and is_clean(m))}
            print(("OK " if meas[t]["clean"] else "-- ") + t, "|", v["license"], "|", m)
        time.sleep(1.5)
    with cf.ThreadPoolExecutor(2) as ex:
        list(ex.map(one, todo))
    out = {k: [{"title": t, **({kk: vv for kk, vv in (meas.get(t) or info.get(t) or {}).items() if kk in ("license", "artist", "desc", "clean", "m", "url", "listen", "size")})}
               for t in v] for k, v in res.items()}
    json.dump(out, open(f"{OUT}/audio.json", "w"), indent=1, ensure_ascii=False)
    json.dump({t: v for t, v in meas.items() if t not in pool}, open(f"{OUT}/pool_new.json", "w"), indent=0, ensure_ascii=False)


def main(part="pics"):
    if part == "audio":
        audio(budget=4.4 * 3600); return
    for step in (images, search):
        try: step()
        except Exception as ex: print("STEP FAILED", step.__name__, ex)


def sheets(src="/tmp/out", dst="q1/321/out"):
    """Contact sheets of the thumbnails (labelled), plus the JSON results, committed to the branch for review."""
    import glob, shutil, subprocess
    os.makedirs(f"{dst}/sheets", exist_ok=True)
    for f in glob.glob(f"{src}/*.json"): shutil.copy(f, dst)
    def sheet(files, labels, out):
        args = ["montage"]
        for f, l in zip(files, labels): args += ["-label", l[:40], f]
        args += ["-tile", "4x", "-geometry", "300x300+6+6", "-pointsize", "13", "-background", "#808080", "-quality", "72", out]
        subprocess.run(args, check=False)
    th = sorted(glob.glob(f"{src}/thumbs/*.jpg"))
    for i in range(0, len(th), 16):
        part = th[i:i + 16]
        sheet(part, [os.path.basename(p)[:-4] for p in part], f"{dst}/sheets/items-{i // 16:02d}.jpg")
    if os.path.exists(f"{src}/search.json"):
        res = json.load(open(f"{src}/search.json"))
        for qi, (q, v) in enumerate(res.items()):
            files = [f"{src}/{h['thumbfile']}" for h in v["hits"] if os.path.exists(f"{src}/{h['thumbfile']}")]
            if files: sheet(files, [f"{i}" for i in range(len(files))], f"{dst}/sheets/q{qi:03d}-{slug(q)}.jpg")
