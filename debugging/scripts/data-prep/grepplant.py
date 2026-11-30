import requests
import json
import os

plants = []

offset = 0
limit = 100

while True:

    url = (
        "https://api.gbif.org/v1/species/search"
        "?highertaxon_key=6"
        f"&limit={limit}"
        f"&offset={offset}"
    )

    print("Fetching", offset)

    r = requests.get(url, timeout=30)

    if r.status_code != 200:
        print("ERROR:", r.status_code)
        break

    data = r.json()

    results = data.get("results", [])

    if not results:
        print("No more results")
        break

    for item in results:

        plants.append({
            "speciesKey": item.get("key"),
            "scientificName": item.get("scientificName"),
            "canonicalName": item.get("canonicalName"),
            "family": item.get("family"),
            "genus": item.get("genus")
        })

    # simpan setiap batch
    with open("plants.json", "w", encoding="utf8") as f:
        json.dump(plants, f, ensure_ascii=False, indent=2)

    print(
        f"Saved {len(plants)} records"
    )

    offset += limit