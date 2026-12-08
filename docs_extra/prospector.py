#!/usr/bin/env python3
"""
prospector.py  -  Jarvis LEGAL lead finder (audit only, no contact).

Finds local businesses that likely have NO website, so YOU can review them
and reach out only through legal, consented channels (in-person, a contact
form they offer, opt-in). It NEVER messages anyone and NEVER scrapes: it
uses the official Google Places API, or a list you provide by hand.

Two modes:
  1) Official Places API (needs your own key, within Google's quotas):
       python prospector.py --key YOUR_KEY --query "Friseur in Stuttgart" \
           --min-rating 4.2 --out audit.csv
     (or set the key once:  setx GOOGLE_PLACES_KEY YOUR_KEY)
  2) Manual list you typed yourself (JSON array of businesses):
       python prospector.py --list my_list.json --out audit.csv

Output: audit.csv + a console summary of candidates with NO website.
No outreach. No automated messages. Review by hand.
"""
import argparse, csv, json, os, sys, time, urllib.parse, urllib.request

PLACES = "https://maps.googleapis.com/maps/api/place"


def _get(url):
    with urllib.request.urlopen(url, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def api_search(key, query, min_rating, limit):
    """Official Places Text Search + Details. Respects quotas with a small delay."""
    out, token, fetched = [], None, 0
    while True:
        q = {"query": query, "key": key}
        if token:
            q["pagetoken"] = token
            time.sleep(2)  # Google needs a moment before next_page_token is valid
        data = _get(f"{PLACES}/textsearch/json?" + urllib.parse.urlencode(q))
        if data.get("status") not in ("OK", "ZERO_RESULTS"):
            print(f"Places API error: {data.get('status')} {data.get('error_message','')}")
            break
        for p in data.get("results", []):
            if fetched >= limit:
                break
            if float(p.get("rating", 0)) < min_rating:
                continue
            fetched += 1
            time.sleep(0.2)
            det = _get(f"{PLACES}/details/json?" + urllib.parse.urlencode({
                "place_id": p["place_id"],
                "fields": "name,formatted_address,formatted_phone_number,website,rating,types,url",
                "key": key}))
            d = det.get("result", {})
            out.append({
                "name": d.get("name", p.get("name", "")),
                "address": d.get("formatted_address", p.get("formatted_address", "")),
                "phone": d.get("formatted_phone_number", ""),
                "rating": d.get("rating", p.get("rating", "")),
                "category": (d.get("types") or [""])[0],
                "has_website": "yes" if d.get("website") else "NO",
                "website": d.get("website", ""),
                "maps_url": d.get("url", ""),
            })
        token = data.get("next_page_token")
        if not token or fetched >= limit:
            break
    return out


def osm_search(shop, limit):
    """Real Stuttgart businesses from OpenStreetMap (open data, no key). Flags those with no 'website' tag."""
    bbox = "48.69,9.04,48.87,9.32"  # Stuttgart
    q = f"""[out:json][timeout:30];
(node["shop"="{shop}"]({bbox});way["shop"="{shop}"]({bbox});
 node["amenity"="{shop}"]({bbox});way["amenity"="{shop}"]({bbox}););
out center tags {int(limit)*3};"""
    mirrors = ["https://overpass-api.de/api/interpreter",
               "https://overpass.kumi.systems/api/interpreter",
               "https://lz4.overpass-api.de/api/interpreter"]
    data = None
    for m in mirrors:
        try:
            req = urllib.request.Request(m, data=urllib.parse.urlencode({"data": q}).encode(),
                                         headers={"User-Agent": "Jarvis-prospector/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8")); break
        except Exception as e:
            print(f"(mirror {m} failed: {e}; trying next)"); time.sleep(2)
    if data is None:
        print("All Overpass mirrors busy. Try again in a minute."); sys.exit(2)
    out = []
    for el in data.get("elements", []):
        t = el.get("tags", {})
        name = t.get("name")
        if not name:
            continue
        addr = " ".join(x for x in [t.get("addr:street", ""), t.get("addr:housenumber", ""),
                                    t.get("addr:postcode", ""), t.get("addr:city", "")] if x).strip()
        site = t.get("website") or t.get("contact:website") or ""
        out.append({
            "name": name,
            "address": addr,
            "phone": t.get("phone") or t.get("contact:phone", ""),
            "rating": "",
            "category": shop,
            "has_website": "yes" if site else "NO",
            "website": site,
            "maps_url": f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
        })
        if len(out) >= limit:
            break
    return out


def from_list(path, min_rating):
    rows = json.loads(open(path, encoding="utf-8-sig").read())
    out = []
    for b in rows:
        if float(b.get("rating", 0) or 0) < min_rating:
            continue
        out.append({
            "name": b.get("name", ""),
            "address": b.get("address", ""),
            "phone": b.get("phone", ""),
            "rating": b.get("rating", ""),
            "category": b.get("category", ""),
            "has_website": "yes" if b.get("website") else "NO",
            "website": b.get("website", ""),
            "maps_url": b.get("maps_url", ""),
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default=os.environ.get("GOOGLE_PLACES_KEY"))
    ap.add_argument("--query", default="Restaurants in Stuttgart")
    ap.add_argument("--list")
    ap.add_argument("--osm", action="store_true", help="use OpenStreetMap open data (no key)")
    ap.add_argument("--shop", default="bakery", help="osm category: bakery, cafe, restaurant, hairdresser, butcher ...")
    ap.add_argument("--min-rating", type=float, default=4.2)
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--out", default="audit.csv")
    ap.add_argument("--build", action="store_true", help="also build a local preview for each no-website business")
    a = ap.parse_args()

    if a.list:
        rows = from_list(a.list, a.min_rating)
    elif a.osm:
        rows = osm_search(a.shop, a.limit)
    elif a.key:
        rows = api_search(a.key, a.query, a.min_rating, a.limit)
    else:
        print("Give --osm  OR  --list my_list.json  OR  --key YOUR_PLACES_KEY.")
        sys.exit(1)

    no_site = [r for r in rows if r["has_website"] == "NO"]
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["name", "address", "phone", "rating", "category", "has_website", "website", "maps_url"])
        w.writeheader()
        w.writerows(rows)

    built = 0
    if a.build and no_site:
        try:
            import site_builder, pathlib
            prev = pathlib.Path(os.path.expanduser("~")) / "Desktop" / "Jarvis_Previews"
            prev.mkdir(parents=True, exist_ok=True)
            for r in no_site:
                safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in r["name"]).strip("_") or "landing"
                (prev / f"{safe}.html").write_text(site_builder.build(r), encoding="utf-8")
                built += 1
        except Exception as e:
            print(f"(preview build skipped: {e})")

    print(f"\nAUDIT: {len(rows)} businesses found, {len(no_site)} with NO website."
          f"\nSaved report: {os.path.abspath(a.out)}"
          + (f"\nPreviews built: {built}  ->  {prev}" if a.build and built else "") + "\n")
    print("Candidates without a website (review by hand, contact only via legal/opt-in channels):")
    for r in no_site[:30]:
        print(f"  - {r['name']}  |  {r['address']}  |  {r['phone']}  |  {r['maps_url']}")
    print("\nReminder: do NOT cold-message these businesses (UWG/DSGVO). Review, then meet them in person or use channels they opened.")


if __name__ == "__main__":
    main()
