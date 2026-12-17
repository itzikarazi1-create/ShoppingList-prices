"""Every reporting store near Modiin Illit, for the app's "add a store" list.

Downloads the Stores file of every chain, keeps the stores in nearby towns and writes
data/nearby_stores.json: [{"key", "scraper", "store_id", "chain", "name", "address", "city"}].
"""
import glob, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(__file__))
import discover_stores as d  # noqa: E402

NEAR = [r"מודיעין", r"קרי?ית\s*ספר", r"שילת", r"חשמונאים", r"מתתיהו", r"לפיד", r"כפר\s*רות", r"\bלוד\b",
        r"modi'?in"]
CODES = {"3797", "1200", "7000"}  # Modiin Illit, Modiin-Maccabim-Reut, Lod


def near(s):
    text = " ".join(s.get(k, "") for k in ("city", "address", "storename", "cityname"))
    return s.get("city", "").strip() in CODES or any(re.search(p, text, re.I) for p in NEAR)


def main():
    from il_supermarket_scarper import ScraperFactory
    by_class = {ScraperFactory.get(n).__name__: n for n in ScraperFactory.all_scrapers_name()}
    if "--no-download" not in sys.argv:
        d.download()
    found = {}
    for chain_dir in sorted(glob.glob(f"{d.DUMPS}/*")):
        scraper = by_class.get(os.path.basename(chain_dir))
        if not scraper or not os.path.isdir(chain_dir):
            continue
        for f in glob.glob(f"{chain_dir}/**/*", recursive=True):
            if not os.path.isfile(f) or "/status" in f:
                continue
            for s in d.stores_in(d.read_xml(f)):
                sid = (s.get("storeid") or s.get("storeno") or "").lstrip("0") or "0"
                if not near(s):
                    continue
                key = f"{scraper}_{sid}"
                found[key] = {"key": key, "scraper": scraper, "store_id": sid,
                              "chain": s.get("chainname") or s.get("subchainname") or scraper,
                              "name": s.get("storename", ""), "address": s.get("address", ""),
                              "city": s.get("city", "")}
    os.makedirs("data", exist_ok=True)
    out = sorted(found.values(), key=lambda s: (s["chain"], s["name"]))
    json.dump({"updated": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "stores": out},
              open("data/nearby_stores.json", "w"), ensure_ascii=False, indent=1)
    print(f"{len(out)} nearby stores")
    for s in out:
        print(s["key"], s["chain"], s["name"], s["address"], s["city"])


if __name__ == "__main__":
    main()
