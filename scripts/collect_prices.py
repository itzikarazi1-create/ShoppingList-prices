"""Step 2 of price comparison: download today's full prices and promotions of the chosen stores.

Reads prices/stores.json  ->  [{"scraper": "MESHMAT_YOSEF_1", "store_id": "5", "name": "..."}]
Writes out/prices/<scraper>_<store>.json.gz:
  {"store": {...}, "updated": "...",
   "items":  {"<barcode>": [name, price, unit_price, unit_label, manufacturer, qty, unit]},
   "promos": [{"id", "desc", "start", "end", "min_qty", "price", "discount_rate", "items": [barcodes]}]}
and out/prices/index.json with one line per store (counts, file date, errors).
"""
import glob, gzip, json, os, re, shutil, sys, time, traceback

sys.path.insert(0, os.path.dirname(__file__))
from discover_stores import read_xml, local  # noqa: E402

OUT = "data"
DUMPS = "dumps_prices"


def download(scraper, store_id, kind):
    from il_supermarket_scarper.scrapper_runner import scrape_one_wrap
    from il_supermarket_scarper.utils.databases import (create_file_output_for_scraper,
                                                        create_status_database_for_scraper)
    from il_supermarket_scarper import FileTypesFilters
    folder = f"{DUMPS}/{scraper}_{store_id}_{kind}"
    shutil.rmtree(folder, ignore_errors=True)
    cfg = {"output_mode": "disk", "base_storage_path": folder}
    scrape_one_wrap(scraper, {
        "limit": 1, "single_pass": True, "store_id": int(store_id),
        "files_types": [getattr(FileTypesFilters, kind).name],
        "file_output": create_file_output_for_scraper(scraper, cfg),
        "status_database": create_status_database_for_scraper(scraper, {"database_type": "json",
                                                                        "base_path": folder + "/status"}),
    })
    files = [f for f in glob.glob(f"{folder}/**/*", recursive=True)
             if os.path.isfile(f) and "/status" not in f]
    return sorted(files)


def leaf(el):
    return {local(c.tag): (c.text or "").strip() for c in el if len(c) == 0}


def num(v):
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


def parse_prices(path):
    items = {}
    for el in read_xml(path).iter():
        if local(el.tag) not in ("item", "product"):
            continue
        k = leaf(el)
        code, price = k.get("itemcode"), num(k.get("itemprice"))
        if not code or price is None:
            continue
        items[code.lstrip("0") or code] = [
            k.get("itemname") or k.get("itemnm", ""), price, num(k.get("unitofmeasureprice")),
            k.get("unitofmeasure", ""), k.get("manufacturername", ""), num(k.get("quantity")),
            k.get("unitqty", "")]
    return items


SAMPLES = {}


def deep_leaf(el):
    """first value of every leaf below el (promo fields are nested differently per chain)"""
    out = {}
    for c in el.iter():
        if c is not el and len(c) == 0:
            out.setdefault(local(c.tag), (c.text or "").strip())
    return out


def parse_promos(path):
    from lxml import etree
    promos = []
    for el in read_xml(path).iter():
        if local(el.tag) not in ("promotion", "sale"):
            continue
        k = deep_leaf(el)
        if len(SAMPLES.setdefault(path, [])) < 2:
            SAMPLES[path].append(etree.tostring(el, encoding="unicode")[:1500])
        codes = sorted({(c.text or "").strip().lstrip("0") for c in el.iter() if local(c.tag) == "itemcode"} - {""})
        if not codes:
            continue
        promos.append({
            "id": k.get("promotionid", ""), "desc": k.get("promotiondescription", ""),
            "start": (k.get("promotionstartdate") or k.get("promotionstartdatetime", "")).replace("T", " ")[:16],
            "end": (k.get("promotionenddate") or k.get("promotionenddatetime", "")).replace("T", " ")[:16],
            "min_qty": num(k.get("minqty")), "price": num(k.get("discountedprice")),
            "discount_rate": num(k.get("discountrate")), "type": k.get("discounttype", ""),
            "reward": k.get("rewardtype", ""), "min_purchase": num(k.get("minpurchaseamount") or k.get("minpurchaseamnt")),
            "coupon": k.get("additionaliscoupon", ""), "remarks": k.get("remarks", "")[:120],
            "weighted": k.get("isweightedpromo", ""), "club": k.get("clubid", ""),
            "items": codes})
    return promos


def club_format_known(raw):
    """Same rules as the app's Promo.parseClub: is this ClubID written in a way we understand?"""
    t = (raw or "").strip()
    if not t or t == "0" or t.startswith("0 ") or t.startswith("0-") or re.match(r"^\d+\s*-\s*.+$", t):
        return True
    tokens = [x.strip() for x in re.split(r"[|&]", re.sub(r'[()"]', " ", t)) if "=" in x]
    if not tokens:
        return False
    for tok in tokens:
        a, b = [x.strip() for x in tok.split("=", 1)]
        kind = a if a.isdigit() else b
        if kind not in ("1", "2", "3"):
            return False
    return True


HIST_DAYS = 120


def update_history(key, items, today):
    """data/hist/<key>.json.gz: {barcode: [[day, price], ...]} – one entry per price change (regular price)."""
    os.makedirs(f"{OUT}/hist", exist_ok=True)
    path = f"{OUT}/hist/{key}.json.gz"
    hist = {}
    if os.path.exists(path):
        try:
            with gzip.open(path, "rt", encoding="utf-8") as f:
                hist = json.load(f).get("items", {})
        except Exception:
            traceback.print_exc()
    cutoff = time.strftime("%Y-%m-%d", time.gmtime(time.time() - HIST_DAYS * 86400))
    for code, row in items.items():
        price = row[1]
        h = hist.setdefault(code, [])
        if not h or h[-1][1] != price:
            if h and h[-1][0] == today:
                h[-1][1] = price
            else:
                h.append([today, price])
    for code in list(hist):
        h = hist[code]
        old = [e for e in h if e[0] < cutoff]
        hist[code] = old[-1:] + [e for e in h if e[0] >= cutoff]   # keep the price in force at the cutoff
        if code not in items and hist[code][-1][0] < cutoff:
            del hist[code]
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump({"since": min((h[0][0] for h in hist.values() if h), default=today), "items": hist},
                  f, ensure_ascii=False, separators=(",", ":"))


def main():
    stores = json.load(open(os.path.join(os.path.dirname(__file__), "stores.json")))
    try:   # the city of each store, for the app's store list (grouped by city)
        cities = {s["key"]: s.get("city", "") for s in json.load(open(f"{OUT}/all_stores.json"))["stores"]}
    except Exception:
        cities = {}
    os.makedirs(OUT, exist_ok=True)
    index = []
    for s in stores:
        key = f"{s['scraper']}_{s['store_id']}"
        entry = {"key": key, **s}
        entry.setdefault("city", cities.get(key, ""))
        data = {"store": s, "updated": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "items": {}, "promos": []}
        for kind, parse, field in (("PRICE_FULL_FILE", parse_prices, "items"),
                                   ("PROMO_FULL_FILE", parse_promos, "promos")):
            try:
                files = download(s["scraper"], s["store_id"], kind)
                entry[kind] = [os.path.basename(f) for f in files]
                if files:
                    data[field] = parse(files[-1])
            except Exception as e:  # keep going with the other stores
                entry[kind + "_error"] = f"{type(e).__name__}: {e}"
                traceback.print_exc()
        entry["items"], entry["promos"] = len(data["items"]), len(data["promos"])
        clubs = sorted({p.get("club") or "" for p in data["promos"]})
        entry["clubs"] = [c for c in clubs if c and not c.startswith("0")]
        entry["unknown_clubs"] = [c for c in clubs if not club_format_known(c)]
        print(key, entry["items"], "items", entry["promos"], "promos", flush=True)
        if data["items"]:
            try:
                update_history(key, data["items"], time.strftime("%Y-%m-%d", time.gmtime()))
            except Exception:
                traceback.print_exc()
            with gzip.open(f"{OUT}/{key}.json.gz", "wt", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        index.append(entry)
    json.dump({"updated": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "stores": index},
              open(f"{OUT}/index.json", "w"), ensure_ascii=False, indent=1)
    # For the workflow: club fields the app may not read well (not committed).
    unknown = [f"- {e['key']} ({e.get('chain', '')}): `{c}`" for e in index for c in e.get("unknown_clubs", [])]
    with open("unknown_clubs.md", "w", encoding="utf-8") as f:
        f.write("\n".join(unknown))


if __name__ == "__main__":
    main()
