"""Every reporting store in the country, for the app's "add a store" screen (chain -> city -> branch).

Downloads the Stores file of every chain and writes data/all_stores.json:
  {"updated", "stores": [{"key", "scraper", "store_id", "chain", "name", "address", "city", "near"}]}
"city" is a name: chains that write the CBS locality code get it translated (data.gov.il list).
"near" marks stores around Modiin Illit (shown first).
"""
import glob, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(__file__))
import discover_stores as d  # noqa: E402

# Towns around Modiin Illit. Matched on the town only: "החשמונאים" is also a street in many cities.
NEAR_TOWNS = {"מודיעין עילית", "מודיעין מכבים רעות", "מודיעין", "לוד", "חשמונאים", "מתתיהו", "לפיד", "כפר רות",
              "שילת", "קרית ספר", "מבוא מודיעים", "כפר האורנים", "מכבים", "רעות"}
NEAR_IN_NAME = [r"מודיעין", r"מודעין", r"קרי?ית\s*ספר", r"שילת"]
CODES = {"3797", "1200", "7000"}  # Modiin Illit, Modiin-Maccabim-Reut, Lod


def near(s, city):
    if s.get("city", "").strip().lstrip("0") in CODES:
        return True
    if re.sub(r"[-\s]+", " ", city).strip() in NEAR_TOWNS:
        return True
    return any(re.search(p, s.get("storename", "")) for p in NEAR_IN_NAME)


CHAINS = {
    "BAREKET": "עוף והודו ברקת", "YAYNO_BITAN_AND_CARREFOUR": "קרפור / יינות ביתן", "CITY_MARKET_SHOPS": "סיטי מרקט",
    "CITY_MARKET_KIRYATGAT": "סיטי מרקט קרית גת", "DOR_ALON": "דור אלון (AM:PM)", "GOOD_PHARM": "גוד פארם",
    "HAZI_HINAM": "חצי חינם", "HET_COHEN_NEW_SOURCE": "ח. כהן", "KESHET": "קשת טעמים", "KING_STORE": "קינג סטור",
    "MAAYAN_2000": "מעיין 2000", "MAHSANI_ASHUK_NEW_SOURCE": "מחסני השוק", "MESHMAT_YOSEF_1": "משנת יוסף",
    "MESHMAT_YOSEF_2": "משנת יוסף", "OSHER_AD": "אושר עד", "POLIZER": "פוליצר", "RAMI_LEVY": "רמי לוי",
    "SALACH_DABACH": "סאלח דבאח", "SHEFA_BARCART_ASHEM": "שפע ברכת השם", "SHUFERSAL": "שופרסל",
    "SHUK_AHIR": "שוק העיר", "STOP_MARKET": "סטופ מרקט", "SUPER_PHARM": "סופר-פארם", "SUPER_YUDA": "סופר יודה",
    "SUPER_SAPIR": "סופר ספיר", "FRESH_MARKET_AND_SUPER_DOSH": "פרש מרקט / סופר דוש", "TIV_TAAM": "טיב טעם",
    "VICTORY_NEW_SOURCE": "ויקטורי", "YELLOW": "יילו (פז)", "YOHANANOF": "יוחננוף", "ZOL_VEBEGADOL": "זול ובגדול",
    "WOLT": "וולט מרקט", "NETIV_HASED": "נתיב החסד (בר-כל)",
}


def clean_name(name):
    return re.sub(r"\s+", " ", re.sub(r"\*?\s*ת\.\s*$", "", name or "")).strip()


def city_names():
    """CBS locality code -> name, from data.gov.il (empty if it cannot be read)."""
    import urllib.request
    url = ("https://data.gov.il/api/3/action/datastore_search?resource_id="
           "5c78e9fa-c2e2-4771-93ff-7f400a12f7ba&limit=5000")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "prices-collector"})
        rows = json.load(urllib.request.urlopen(req, timeout=60))["result"]["records"]
        out = {}
        for r in rows:
            code = str(r.get("סמל_ישוב") or r.get("סמל ישוב") or "").strip().lstrip("0")
            name = re.sub(r"\s+", " ", str(r.get("שם_ישוב") or r.get("שם ישוב") or "")).strip()
            if code and name:
                out[code] = name.replace("(", "").replace(")", "")
        print(f"{len(out)} locality names")
        return out
    except Exception as e:
        print("locality names unavailable:", e)
        return {}


def clean_city(raw, names):
    t = re.sub(r"\s+", " ", (raw or "")).strip()
    if t.isdigit():
        return names.get(t.lstrip("0"), "")
    return t.replace("-", " ").strip()


def main():
    from il_supermarket_scarper import ScraperFactory
    by_class = {ScraperFactory.get(n).__name__: n for n in ScraperFactory.all_scrapers_name()}
    if "--no-download" not in sys.argv:
        d.download()
    names = city_names()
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
                key = f"{scraper}_{sid}"
                found[key] = {"key": key, "scraper": scraper, "store_id": sid,
                              "chain": CHAINS.get(scraper) or s.get("chainname") or scraper,
                              "name": clean_name(s.get("storename", "")),
                              "address": "" if (s.get("address") or "").strip().lower() == "unknown" else (s.get("address") or "").strip(),
                              "city": clean_city(s.get("city", ""), names)}
                found[key]["near"] = near(s, found[key]["city"])
    os.makedirs("data", exist_ok=True)
    # A chain whose site did not answer this time keeps its stores from last time (sites fail often).
    try:
        got = {s["scraper"] for s in found.values()}
        old = [s for s in json.load(open("data/all_stores.json"))["stores"] if s["scraper"] not in got]
        for s in old:
            found[s["key"]] = s
        print(f"kept {len(old)} stores of chains that did not answer: {sorted({s['scraper'] for s in old})}")
    except Exception as e:
        print("no previous list:", e)
    out = sorted(found.values(), key=lambda s: (not s["near"], s["chain"], s["city"], s["name"]))
    json.dump({"updated": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "stores": out},
              open("data/all_stores.json", "w"), ensure_ascii=False, indent=1)
    print(f"{len(out)} stores, {sum(s['near'] for s in out)} near Modiin Illit, "
          f"{sum(1 for s in out if not s['city'])} without a city")
    for s in out:
        if s["near"]:
            print(s["key"], s["chain"], s["name"], s["address"], s["city"])


if __name__ == "__main__":
    main()
