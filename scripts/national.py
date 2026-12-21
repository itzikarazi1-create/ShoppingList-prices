"""Prices of every reporting store in the country, one chain per run (the workflow runs the chains in parallel).

python scripts/national.py CHAIN
  reads data/all_stores.json, downloads today's full prices and promotions of every store of CHAIN
  (stores already collected by collect_prices.py are skipped: they are in data/ with their history),
  writes national/<KEY>.json.gz (same format as data/<KEY>.json.gz) and national/summary-CHAIN.json.
The workflow uploads the files to the GitHub release "p-CHAIN" (release files do not grow the git history)
and merge_national.py writes data/national.json.gz, the list the app reads.
"""
import gzip, json, os, sys, time, traceback

sys.path.insert(0, os.path.dirname(__file__))
import collect_prices as c  # noqa: E402

OUT = "national"
BUDGET = 5 * 3600 - 15 * 60   # stop before the job's 6-hour limit (and leave time to upload)


def main():
    chain = sys.argv[1]
    started = time.time()
    collected = {f"{s['scraper']}_{s['store_id']}" for s in json.load(open("scripts/stores.json"))}
    stores = [s for s in json.load(open("data/all_stores.json"))["stores"]
              if s["scraper"] == chain and s["key"] not in collected]
    os.makedirs(OUT, exist_ok=True)
    summary = []
    for i, s in enumerate(stores):
        if time.time() - started > BUDGET:
            print(f"time budget used: {len(stores) - i} stores left for the next run", flush=True)
            break
        data = {"store": {k: s.get(k, "") for k in ("scraper", "store_id", "chain", "name", "address", "city")},
                "updated": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "items": {}, "promos": []}
        for kind, parse, field in (("PRICE_FULL_FILE", c.parse_prices, "items"),
                                   ("PROMO_FULL_FILE", c.parse_promos, "promos")):
            try:
                files = c.download(chain, s["store_id"], kind)
                if files:
                    data[field] = parse(files[-1])
                for f in files:
                    os.remove(f)
            except Exception:
                traceback.print_exc()
        c.SAMPLES.clear()
        print(s["key"], len(data["items"]), "items", len(data["promos"]), "promos", flush=True)
        if data["items"]:
            with gzip.open(f"{OUT}/{s['key']}.json.gz", "wt", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            summary.append({"key": s["key"], "items": len(data["items"]), "promos": len(data["promos"]),
                            "updated": data["updated"]})
    json.dump(summary, open(f"{OUT}/summary-{chain}.json", "w"), ensure_ascii=False)
    print(f"{chain}: {len(summary)} of {len(stores)} stores with prices, {int(time.time() - started)}s")


if __name__ == "__main__":
    main()
