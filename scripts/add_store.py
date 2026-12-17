"""Adds a store from data/nearby_stores.json to scripts/stores.json (used by the store-request workflow).

Usage: add_store.py "<issue title>"   e.g. "הוספת חנות: SHUFERSAL_119"
Prints the added store's line, or exits 1 with a reason.
"""
import json, os, re, sys

here = os.path.dirname(__file__)
m = re.search(r"([A-Z0-9_]+?)_(\d+)\s*$", sys.argv[1].strip())
if not m:
    sys.exit("no store key in the title")
key = f"{m.group(1)}_{m.group(2)}"
nearby = {s["key"]: s for s in json.load(open("data/nearby_stores.json"))["stores"]}
if key not in nearby:
    sys.exit(f"{key} is not in the nearby stores list")
path = os.path.join(here, "stores.json")
stores = json.load(open(path))
if any(f"{s['scraper']}_{s['store_id']}" == key for s in stores):
    print(f"{key} already collected"); sys.exit(0)
s = nearby[key]
stores.append({"scraper": s["scraper"], "store_id": s["store_id"], "chain": s["chain"], "name": s["name"],
               "address": s["address"], "default": False})
with open(path, "w", encoding="utf-8") as f:
    f.write("[\n" + ",\n".join(" " + json.dumps(x, ensure_ascii=False) for x in stores) + "\n]\n")
print(f"added {key}: {s['chain']} {s['name']}")
