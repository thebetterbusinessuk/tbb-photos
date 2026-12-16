"""Build a library of freely licensed Wikimedia Commons photos for the brands in brands.json.

Each brand gets media/<slug>/ with c01.jpg..., credits.json (author, licence, page for every photo),
a numbered contact.jpg and DONE. media/index.json lists every brand and how many photos it has.
Runs on a schedule and on edits to brands.json; it works through unfinished brands within a time budget,
so a long list just takes a few runs. Only CC0, public domain, CC BY and CC BY-SA photos are kept.
Brands that got no photos are retried on the next two runs. To refetch a brand, delete its media/<slug>/DONE.
"""
import glob, io, json, os, re, time
import requests
from PIL import Image, ImageDraw

UA = {"User-Agent": "tbb-photos/1.0 (thebetterbusiness.org; photo library for original social videos)"}
FREE = re.compile(r"^(CC0|Public domain|PD|CC BY(-SA)? [0-9.]+)", re.I)
RUN_BUDGET = 35 * 60      # seconds per run
BRAND_BUDGET = 5 * 60     # seconds per brand
START = time.time()

def left(deadline): return deadline - time.time()

def get(url, deadline, **kw):
    r = None
    for attempt in range(3):
        if left(deadline) < 5:
            raise TimeoutError("time budget used up")
        if attempt:
            wait = int((r.headers.get("Retry-After") or 0) if r is not None else 0) or 4 * attempt
            time.sleep(min(wait, 15, max(0, left(deadline) - 5)))
        else:
            time.sleep(1.0)
        r = requests.get(url, headers=UA, timeout=(10, 25), **kw)
        if r.status_code not in (429, 500, 502, 503, 504):
            break
    r.raise_for_status()
    return r

def strip(html):
    return re.sub(r"<[^>]+>", "", html or "").strip()

def save(content, path):
    im = Image.open(io.BytesIO(content)).convert("RGB")
    im.thumbnail((1400, 1400))
    im.save(path, quality=85)
    return im.size

def commons(query, n, deadline):
    r = get("https://commons.wikimedia.org/w/api.php", deadline, params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrsearch": query,
        "gsrlimit": 30, "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 1280,
        "iiextmetadatafilter": "LicenseShortName|Artist|ImageDescription"}).json()
    if "error" in r or "query" not in r:
        # either a throttling/error body or no matches at all; retried a couple of times, and the
        # reply is kept in credits.json so it can be checked
        raise RuntimeError("Commons said: " + json.dumps(r.get("error", r))[:160])
    pages = sorted(r.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    out = []
    for p in pages:
        ii = p["imageinfo"][0]; m = ii.get("extmetadata", {})
        lic = strip(m.get("LicenseShortName", {}).get("value"))
        if ii.get("mime") not in ("image/jpeg", "image/png") or not FREE.match(lic) or ii["width"] < 600:
            continue
        out.append({"title": p["title"][5:], "url": ii.get("thumburl") or ii["url"], "licence": lic,
                    "author": strip(m.get("Artist", {}).get("value"))[:80],
                    "page": ii.get("descriptionurl", "")})
        if len(out) >= n:
            break
    return out

def finish(out, credits, jobs, attempt=1):
    json.dump(credits, open(f"{out}/credits.json", "w"), indent=1)
    ok = [c for c in credits if c.get("file")]
    if ok:
        W, H, cols = 320, 240, 4
        sheet = Image.new("RGB", (cols * W, ((len(ok) + cols - 1) // cols) * H), "white")
        d = ImageDraw.Draw(sheet)
        for i, c in enumerate(ok):
            t = Image.open(f"{out}/{c['file']}"); t.thumbnail((W, H - 4))
            x, y = (i % cols) * W, (i // cols) * H
            sheet.paste(t, (x, y)); d.rectangle([x, y, x + 70, y + 26], fill="black"); d.text((x + 6, y + 6), c["name"], fill="white")
        sheet.save(f"{out}/contact.jpg", quality=85)
    open(f"{out}/DONE", "w").write(f"{len(ok)} of {len(jobs)} downloaded" + ("" if ok else f" (try {attempt})") + "\n")
    print(os.path.basename(out), len(ok), "of", len(jobs), flush=True)

cfg = json.load(open("brands.json"))
per = min(cfg.get("per_search", 5), 8)
def tries(out):
    """How many runs already got 0 photos for this brand (0 if it has photos or was never tried)."""
    try:
        t = open(f"{out}/DONE").read()
    except FileNotFoundError:
        return 0
    if not t.startswith("0 of"):
        return 99  # has photos: done
    m = re.search(r"try (\d+)", t)
    return int(m.group(1)) if m else 1

for b in cfg["brands"]:
    out = f"media/{b['slug']}"
    n = tries(out)
    if n >= 3:   # done, or tried three times with nothing found
        continue
    if left(START + RUN_BUDGET) < 90:
        print("run budget used up; the rest wait for the next run", flush=True)
        break
    os.makedirs(out, exist_ok=True)
    deadline = min(time.time() + BRAND_BUDGET, START + RUN_BUDGET)
    credits, jobs, k = [], [], 0
    for q in b["searches"]:
        if left(deadline) < 20:
            credits.append({"search": q, "error": "skipped: time budget"}); continue
        for attempt in range(3):
            try:
                for c in commons(q, per, deadline):
                    k += 1; c["name"] = f"c{k:02d}"; c["search"] = q; jobs.append(c)
                break
            except Exception as e:
                if attempt == 2 or left(deadline) < 40:
                    credits.append({"search": q, "error": str(e)[:200]}); break
                time.sleep(15 * (attempt + 1))
        time.sleep(3)  # be gentle with the Commons API
    for j in jobs:
        if left(deadline) < 8:
            j["error"] = "skipped: time budget"; credits.append(j); continue
        try:
            r = get(j["url"], deadline)
            j["size"] = save(r.content, f"{out}/{j['name']}.jpg"); j["file"] = f"{j['name']}.jpg"
        except Exception as e:
            j["error"] = str(e)[:200]
        credits.append(j)
    finish(out, credits, jobs, n + 1)

index = {}
for b in cfg["brands"]:
    p = f"media/{b['slug']}/credits.json"
    if os.path.exists(p):
        k = sum(1 for c in json.load(open(p)) if c.get("file"))
        if k:
            index[b["slug"]] = {"name": b["name"], "photos": k}
json.dump(index, open("media/index.json", "w"), indent=1)
print(f"run took {time.time() - START:.0f}s; {len(index)} of {len(cfg['brands'])} brands have photos", flush=True)
