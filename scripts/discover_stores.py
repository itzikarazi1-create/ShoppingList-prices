"""Step 1 of price comparison: find every reporting chain's stores in Modiin Illit.

Downloads the latest Stores file of every chain (via il-supermarket-scraper),
parses them, and writes:
  out/stores_modiin_illit.json   stores whose city/address is Modiin Illit
  out/chains_report.json         per chain: did the download work, how many stores
"""
import glob, gzip, io, json, os, re, sys, time, zipfile
from lxml import etree

OUT = "out"
DUMPS = "dumps"
CITY_PATTERNS = [r"מודיעין\s*[-]?\s*עילית", r"מודיעין\s*ע['׳\"]?\s", r"קרי?ית\s*ספר", r"modi'?in\s*illit"]
CITY_CODES = {"3797"}  # CBS locality code of Modiin Illit


def download():
    from il_supermarket_scarper import ScarpingTask, FileTypesFilters, ScraperFactory
    names = list(dict.fromkeys(ScraperFactory.all_scrapers_name() + ["NETIV_HASED"]))
    t = ScarpingTask(enabled_scrapers=names, files_types=[FileTypesFilters.STORE_FILE.name],
                     multiprocessing=6, timeout_in_seconds=25 * 60,
                     output_configuration={"output_mode": "disk", "base_storage_path": DUMPS})
    th = t.start(limit=2, single_pass=True)
    th.join(timeout=40 * 60)
    return names


def read_xml(path):
    data = open(path, "rb").read()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    elif data[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(data)); data = z.read(z.namelist()[0])
    parser = etree.XMLParser(recover=True, huge_tree=True)
    try:
        return etree.fromstring(data, parser)
    except Exception:
        for enc in ("utf-16", "utf-8-sig", "windows-1255"):
            try:
                return etree.fromstring(data.decode(enc).encode("utf-8"), parser)
            except Exception:
                pass
    return None


def local(tag):
    return tag.split("}")[-1].lower() if isinstance(tag, str) else ""


def stores_in(root):
    """Yields dicts of the leaf fields of every element that has a store id child."""
    if root is None:
        return
    chain_id = None
    for el in root.iter():
        if local(el.tag) == "chainid" and (el.text or "").strip():
            chain_id = el.text.strip(); break
    for el in root.iter():
        kids = {local(c.tag): (c.text or "").strip() for c in el if len(c) == 0}
        if "storeid" in kids or "storeno" in kids:
            kids.setdefault("chainid", chain_id or "")
            yield kids


def is_modiin_illit(s):
    text = " ".join(v for k, v in s.items() if k in ("city", "address", "storename", "cityname"))
    if any(re.search(p, text, re.I) for p in CITY_PATTERNS):
        return True
    return s.get("city", "").strip() in CITY_CODES


def main():
    os.makedirs(OUT, exist_ok=True)
    started = time.time()
    names = download() if "--no-download" not in sys.argv else []
    report, found, everything = {}, [], []
    for chain_dir in sorted(glob.glob(f"{DUMPS}/*")):
        if not os.path.isdir(chain_dir) or chain_dir.endswith("status"):
            continue
        chain = os.path.basename(chain_dir)
        files = [f for f in glob.glob(f"{chain_dir}/**/*", recursive=True) if os.path.isfile(f)]
        count, sample_city = 0, None
        for f in files:
            for s in stores_in(read_xml(f)):
                count += 1
                everything.append([chain, s.get("storeid") or s.get("storeno"), s.get("storename", ""),
                                   s.get("address", ""), s.get("city", "")])
                sample_city = sample_city or s.get("city")
                if is_modiin_illit(s):
                    found.append({"chain_folder": chain, "file": os.path.basename(f), **s})
        report[chain] = {"files": [os.path.basename(f) for f in files][:5], "stores": count, "sample_city": sample_city}
    for n in names:
        report.setdefault(n, {"files": [], "stores": 0, "note": "no files downloaded"})
    # de-duplicate (two Stores files per chain)
    uniq = {(s.get("chainid"), s.get("subchainid"), s.get("storeid") or s.get("storeno")): s for s in found}
    json.dump(sorted(uniq.values(), key=lambda s: s["chain_folder"]), open(f"{OUT}/stores_modiin_illit.json", "w"),
              ensure_ascii=False, indent=1)
    json.dump(everything, open(f"{OUT}/all_stores.json", "w"), ensure_ascii=False)
    json.dump({"seconds": int(time.time() - started), "chains": report}, open(f"{OUT}/chains_report.json", "w"),
              ensure_ascii=False, indent=1)
    print(f"found {len(uniq)} stores in Modiin Illit; chains with stores: {sum(1 for r in report.values() if r['stores'])}")


if __name__ == "__main__":
    main()
