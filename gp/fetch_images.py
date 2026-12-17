#!/usr/bin/env python3
"""Fetch the archival imagery for the Great Pyramid video from Wikimedia Commons.

Reads gp/shots.json (the shot map). For every shot whose kind is a real image
(photo / engraving / art / artifact) it resolves the "Commons: <query>" source to
a real, FREE, high-res file via the Commons API, downloads a 1920-wide render,
converts to JPEG, and saves it under gp/img/.  No image is reused: repeated
queries are diversified to different files.

Outputs:
  gp/img/<n>_<slug>.jpg   one per shot
  gp/img-map.json         [{n,cap,query,file,title,page,license,w,h,ok}]
  gp/report.txt           human summary (misses especially)
Runs on a GitHub runner (needs `pillow`).  Never on the potato.
"""
import json, os, re, sys, time, urllib.parse, urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA  = "greatpyramid-assetfetch/1.1 (https://github.com/Skullface5; azmmeli146@gmail.com)"
OUT = "gp/img"
REAL = {"photo", "engraving", "art", "artifact"}

# Queries that come back empty on Commons -> known-working equivalents.
OVERRIDES = {
 "Giza cattle bones": "cattle bones excav",
 "Giza plateau panorama": "Giza pyramids panorama",
 "Saqqara complex": "Saqqara",
 "Heit el-Ghurab": "Giza workers village",
 "Wadi al-Jarf": "Wadi el-Jarf",
 "Wadi al-Jarf excavation": "Wadi el-Jarf",
 "nilometer engraving": "nilometer",
 "ScanPyramids corridor": "ScanPyramids",
 "pyramid night stars": "Giza pyramids night",
 "Osiris relief": "Osiris",
 "Khafre causeway view": "Khafre causeway",
 "drought Egypt landscape": "drought",
 "rock-cut tomb facade": "rock-cut tomb",
}

def api(params):
    params = dict(params); params["format"] = "json"
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return {}

def _raw_search(query, limit):
    # NO extmetadata: that field bloats the response (~1MB for 30 files) and makes
    # the API sporadically fail to parse. Commons only hosts free files anyway.
    d = api({"action":"query","generator":"search","gsrsearch":query,
             "gsrnamespace":6,"gsrlimit":limit,"prop":"imageinfo",
             "iiprop":"url|size|mime","iiurlwidth":1920})
    pages = d.get("query", {}).get("pages", {})
    rows = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        if not ii: continue
        mime = ii.get("mime", "")
        if mime not in ("image/jpeg","image/png","image/tiff"): continue
        w, h = ii.get("width",0), ii.get("height",0)
        if w < 960: continue
        rows.append({"title": p.get("title",""), "w":w, "h":h, "mime":mime,
                     "url": ii.get("url"), "thumb": ii.get("thumburl") or ii.get("url"),
                     "page": ii.get("descriptionurl",""), "lic": "Commons",
                     "score": (1 if w >= h else 0)*2 + (w*min(h,w)) / 1e7})
    rows.sort(key=lambda r: -r["score"])
    return rows

def search(query, limit=25):
    # cascade the query down (drop trailing words, incl. to 1 word) until something comes back
    words = query.split()
    for cut in range(len(words), 0, -1):
        q = " ".join(words[:cut])
        rows = _raw_search(q, limit)
        if rows:
            return rows
    return []

def slug(s, m=40):
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s[:m] or "img"

def download(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            if len(data) < 4000: raise ValueError("too small")
            from PIL import Image
            import io
            im = Image.open(io.BytesIO(data)).convert("RGB")
            if im.width > 1920:
                im = im.resize((1920, round(im.height*1920/im.width)), Image.LANCZOS)
            im.save(path, "JPEG", quality=90, optimize=True)
            return im.size
        except Exception as e:
            if attempt == 2: raise
            time.sleep(2*(attempt+1))

def main():
    shots = json.load(open("gp/shots.json"))
    os.makedirs(OUT, exist_ok=True)
    arch = [s for s in shots if s["kind"] in REAL]
    # CURATED: exact verified Commons file titles for specific shots (override the
    # generic search, which has pulled unrelated stock in the past).
    if os.path.exists("gp/img-curated.json"):
        curated = json.load(open("gp/img-curated.json"))
    else:
        curated = {}
    def resolve_title(t):
        # returns (file, w, h) or None
        d = api({"action":"query","titles":t,"prop":"imageinfo",
                 "iiprop":"url|size|mime","iiurlwidth":1920})
        for p in d.get("query",{}).get("pages",{}).values():
            ii = (p.get("imageinfo") or [{}])[0]
            if ii and ii.get("mime","") in ("image/jpeg","image/png","image/tiff"):
                return (ii.get("url"), ii.get("width",0), ii.get("height",0),
                        p.get("title",""), ii.get("descriptionurl",""))
        return None
    # pre-resolve candidate lists per unique query
    qcache = {}
    used_titles = set()      # never reuse the same Commons file
    per_query_hits = {}      # query -> how many times used
    out, report = [], []
    for s in arch:
        raw = s["src"].split(":",1)[-1].strip()
        if "deir el-bersha" in raw.lower():
            raw = "Djehutihotep"
        raw = OVERRIDES.get(raw, raw)
        n = s["n"]
        # --- curated path ---
        if str(n) in curated:
            t = curated[str(n)]
            got = resolve_title(t)
            if got:
                url, w, h, title, page = got
                fn = f"{n:03d}_{slug(s['cap'])}.jpg"
                path = os.path.join(OUT, fn)
                try:
                    size = download(url, path)
                    out.append({"n":n,"cap":s["cap"],"query":t,"file":f"{OUT}/{fn}",
                                "title":title,"page":page,"license":"Commons","curated":True,
                                "w":size[0],"h":size[1],"ok":True})
                    report.append(f"OK    #{n:>3} {size[0]}x{size[1]:<5} [curated] {title[:60]}")
                    continue
                except Exception as e:
                    report.append(f"DLERR #{n:>3} {s['cap'][:36]:36}  {e}")
            else:
                report.append(f"MISS  #{n:>3} {s['cap'][:36]:36}  << curated {t}")
                out.append({"n":n,"cap":s["cap"],"query":t,"file":None,"ok":False,"curated":True})
                continue
        # --- generic fallback (unchanged) ---
        tries = [raw]
        short = " ".join(raw.split()[:3])
        if short != raw: tries.append(short)
        chosen = None
        for q in tries:
            if q not in qcache:
                qcache[q] = search(q)
            cand = qcache[q]
            pick = next((c for c in cand if c["title"] not in used_titles),
                        cand[0] if cand else None)
            if pick:
                chosen = (q, pick); break
        if not chosen:
            out.append({"n":n,"cap":s["cap"],"query":raw,"file":None,"ok":False})
            report.append(f"MISS  #{n:>3} {s['cap'][:36]:36}  << {raw}")
            continue
        q, pick = chosen
        per_query_hits[q] = per_query_hits.get(q, 0) + 1
        used_titles.add(pick["title"])
        fn = f"{n:03d}_{slug(s['cap'])}.jpg"
        path = os.path.join(OUT, fn)
        try:
            size = download(pick["thumb"], path)
        except Exception as e:
            out.append({"n":n,"cap":s["cap"],"query":q,"file":None,"ok":False,"err":str(e)[:80]})
            report.append(f"DLERR #{n:>3} {s['cap'][:36]:36}  {e}")
            continue
        out.append({"n":n,"cap":s["cap"],"query":q,"file":f"{OUT}/{fn}",
                    "title":pick["title"],"page":pick["page"],"license":pick["lic"],
                    "w":size[0],"h":size[1],"ok":True})
        report.append(f"OK    #{n:>3} {size[0]}x{size[1]:<5} [{pick['lic'][:10]:10}] {pick['title'][:60]}")
    json.dump(out, open("gp/img-map.json","w"), indent=1, ensure_ascii=False)
    ok = sum(1 for r in out if r.get("ok"))
    open("gp/report.txt","w").write("\n".join(report) +
        f"\n\nTOTAL {len(out)}  OK {ok}  MISS/DLERR {len(out)-ok}\n")
    print(f"archival shots: {len(arch)}  OK: {ok}  fail: {len(out)-ok}")
    for line in report:
        if not line.startswith("OK"): print(line)

if __name__ == "__main__":
    main()