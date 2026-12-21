"""Writes data/national.json.gz: every store in the country the app can compare.

{"updated", "stores": [{"key", "chain", "name", "address", "city", "items", "promos", "updated", "tag"}]}
"tag" is the GitHub release holding <key>.json.gz. A store whose download failed today keeps
yesterday's entry (its file stays in the release), so a flaky chain site does not empty the list.
Reads the summaries in national/ (one per chain) and the previous data/national.json.gz.
"""
import glob, gzip, json, os, time

PATH = "data/national.json.gz"


def main():
    old = {}
    if os.path.exists(PATH):
        try:
            with gzip.open(PATH, "rt", encoding="utf-8") as f:
                old = {s["key"]: s for s in json.load(f)["stores"]}
        except Exception as e:
            print("previous list unreadable:", e)
    info = {s["key"]: s for s in json.load(open("data/all_stores.json"))["stores"]}
    collected = {f"{s['scraper']}_{s['store_id']}" for s in json.load(open("scripts/stores.json"))}
    fresh = {}
    for path in glob.glob("national/**/summary-*.json", recursive=True):
        chain = os.path.basename(path)[len("summary-"):-len(".json")]
        for e in json.load(open(path)):
            fresh[e["key"]] = {**e, "tag": "p-" + chain}
    out = []
    for key in sorted(set(old) | set(fresh)):
        if key in collected or key not in info:   # collected in data/, or no longer reporting
            continue
        s, e = info[key], fresh.get(key) or old[key]
        out.append({"key": key, "chain": s["chain"], "name": s["name"], "address": s["address"], "city": s["city"],
                    "items": e["items"], "promos": e.get("promos", 0), "updated": e["updated"], "tag": e["tag"]})
    with gzip.open(PATH, "wt", encoding="utf-8") as f:
        json.dump({"updated": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "stores": out},
                  f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(out)} stores ({len(fresh)} updated today)")


if __name__ == "__main__":
    main()
