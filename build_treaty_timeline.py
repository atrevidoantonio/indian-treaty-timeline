import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Usage: python build_treaty_timeline.py ["path to the Great Sioux Nation folder"]
# Reads the project's treaty index, Royce first-cession acreage and Heitman's
# engagement list, then writes indian_treaties.html from timeline_template.html.

timeline_directory = Path(__file__).resolve().parent
project_directory = Path(sys.argv[1]) if len(sys.argv) > 1 else timeline_directory.parent
treaty_index_path = project_directory / "treaties" / "data" / "treaties.js"
cession_path = project_directory / "data" / "cessions" / "cessions_first_acres.csv"
engagement_path = project_directory / "data" / "heitman" / "heitman_engagements_1790_1902.csv"

first_year, last_year = 1778, 1911
minimum_priced_acres = 10_000
eras = [
    {"key": "northwest", "start": 1778, "end": 1814},
    {"key": "removal", "start": 1815, "end": 1849},
    {"key": "west", "start": 1850, "end": 1868},
    {"key": "after", "start": 1869, "end": 1911},
]

# Treaty index (Spirling 2012, with the project's date corrections and audited payments) ####

index_text = treaty_index_path.read_text(encoding="utf-8")
treaty_index = json.loads(index_text[index_text.index("=") + 1:].rstrip().rstrip(";"))
status_of = {"V": "ratified", "U": "unratified", "R": "unratified", "A": "agreement"}

treaties = []
for record in treaty_index:
    year = int(record["d"][:4])
    first_acres = record.get("fa") or 0
    payment = record.get("sc")
    priced = payment is not None and first_acres >= minimum_priced_acres
    treaties.append({
        "id": record["id"],
        "date": record["d"],
        "year": year,
        "status": status_of[record["k"]],
        "nations": record["n"],
        "place": record["p"],
        "state": record["s"],
        "acres": first_acres,
        "payment": payment,
        "sale_proceeds": record.get("pk") == "P",
        "price": payment / first_acres if priced else None,
    })
# Spirling's corpus begins in 1784. The Treaty of Fort Pitt with the Delaware (7 Stat. 13), the first
# U.S. treaty with a Native nation, is added here; the National Archives records it as never ratified.
treaties.insert(0, {
    "id": "U0000",
    "date": "1778-09-17",
    "year": 1778,
    "status": "unratified",
    "nations": ["Delaware"],
    "place": "Fort Pitt",
    "state": "PA",
    "acres": 0,
    "payment": None,
    "sale_proceeds": False,
    "price": None,
})
assert len({treaty["id"] for treaty in treaties}) == len(treaties)

# Royce first cessions and Army engagements ####

acres_by_year = defaultdict(lambda: {"treaty": 0.0, "other": 0.0})
with open(cession_path, encoding="utf-8", newline="") as handle:
    for row in csv.DictReader(handle):
        if not row["cession_date"][:4].isdigit():
            assert float(row["first_cession_acres"] or 0) == 0
            continue
        instrument = "treaty" if row["instrument"] == "Ratified treaty" else "other"
        acres_by_year[int(row["cession_date"][:4])][instrument] += float(row["first_cession_acres"] or 0)
last_cession_year = max(year for year, acres in acres_by_year.items() if sum(acres.values()) > 0)

engagements_by_year = Counter()
with open(engagement_path, encoding="utf-8", newline="") as handle:
    for row in csv.DictReader(handle):
        if row["opponent_class"] == "indian":
            engagements_by_year[int(row["year"])] += 1

annual = []
for year in range(first_year, last_year + 1):
    signed = [treaty for treaty in treaties if treaty["year"] == year]
    annual.append({
        "year": year,
        "ratified": sum(treaty["status"] == "ratified" for treaty in signed),
        "unratified": sum(treaty["status"] == "unratified" for treaty in signed),
        "agreement": sum(treaty["status"] == "agreement" for treaty in signed),
        "treaty_acres": round(acres_by_year[year]["treaty"]),
        "other_acres": round(acres_by_year[year]["other"]),
        "engagements": engagements_by_year[year],
    })

# Summary figures quoted in the text ####


def price_summary(rows):
    priced = [
        treaty for treaty in rows
        if treaty["price"] is not None and treaty["status"] == "ratified"
    ]
    if not priced:
        return {"priced": 0}
    return {
        "priced": len(priced),
        "median_price": statistics.median(treaty["price"] for treaty in priced),
        "aggregate_price": sum(t["payment"] for t in priced) / sum(t["acres"] for t in priced),
        "priced_payment": sum(treaty["payment"] for treaty in priced),
        "priced_acres": sum(treaty["acres"] for treaty in priced),
        "no_payment": sum(treaty["payment"] == 0 for treaty in priced),
        "under_ten_cents": sum(treaty["price"] < 0.10 for treaty in priced),
    }


total_acres = sum(row["treaty_acres"] + row["other_acres"] for row in annual)
total_engagements = sum(engagements_by_year.values())
ratified = [treaty for treaty in treaties if treaty["status"] == "ratified"]
ranked_years = sorted(annual, key=lambda row: -(row["treaty_acres"] + row["other_acres"]))
peak_engagement_year = max(annual, key=lambda row: row["engagements"])
peak_treaty_year = max(annual, key=lambda row: row["ratified"])

summary = {
    "ratified": len(ratified),
    "unratified": sum(treaty["status"] == "unratified" for treaty in treaties),
    "agreements": sum(treaty["status"] == "agreement" for treaty in treaties),
    "first_ratified_year": min(treaty["year"] for treaty in ratified),
    "last_ratified_year": max(treaty["year"] for treaty in ratified),
    "total_acres": total_acres,
    "treaty_acres": sum(row["treaty_acres"] for row in annual),
    "other_acres": sum(row["other_acres"] for row in annual),
    "last_cession_year": last_cession_year,
    "top_year": ranked_years[0]["year"],
    "top_year_acres": ranked_years[0]["treaty_acres"] + ranked_years[0]["other_acres"],
    "top_five_years": sorted(row["year"] for row in ranked_years[:5]),
    "top_five_acres": sum(row["treaty_acres"] + row["other_acres"] for row in ranked_years[:5]),
    "peak_treaty_year": peak_treaty_year["year"],
    "peak_treaty_count": peak_treaty_year["ratified"],
    "engagements": total_engagements,
    "engagements_after_last_treaty": sum(
        count for year, count in engagements_by_year.items() if year > 1868
    ),
    "engagements_1866_1880": sum(
        count for year, count in engagements_by_year.items() if 1866 <= year <= 1880
    ),
    "peak_engagement_year": peak_engagement_year["year"],
    "peak_engagement_count": peak_engagement_year["engagements"],
    "california_unratified": sum(
        treaty["status"] == "unratified" and treaty["state"] == "CA" and treaty["year"] in (1851, 1852)
        for treaty in treaties
    ),
    "california_other_acres": round(acres_by_year[1851]["other"] + acres_by_year[1852]["other"]),
    "largest_payment": max(
        (treaty for treaty in treaties if treaty["payment"]), key=lambda treaty: treaty["payment"]
    )["id"],
    "minimum_priced_acres": minimum_priced_acres,
    "unratified_priced": sum(
        treaty["price"] is not None and treaty["status"] == "unratified" for treaty in treaties
    ),
    "unratified_priced_no_payment": sum(
        treaty["price"] == 0 and treaty["status"] == "unratified" for treaty in treaties
    ),
    **price_summary(treaties),
}

for era in eras:
    rows = [row for row in annual if era["start"] <= row["year"] <= era["end"]]
    signed = [treaty for treaty in treaties if era["start"] <= treaty["year"] <= era["end"]]
    era_ratified = [treaty for treaty in signed if treaty["status"] == "ratified"]
    era.update({
        "ratified": len(era_ratified),
        "unratified": sum(treaty["status"] == "unratified" for treaty in signed),
        "agreements": sum(treaty["status"] == "agreement" for treaty in signed),
        "treaty_acres": sum(row["treaty_acres"] for row in rows),
        "other_acres": sum(row["other_acres"] for row in rows),
        "engagements": sum(row["engagements"] for row in rows),
        "washington": sum("Washington" in treaty["place"] for treaty in era_ratified),
        **price_summary(signed),
    })
    era["acres"] = era["treaty_acres"] + era["other_acres"]
assert sum(era["acres"] for era in eras) == total_acres
assert sum(era["ratified"] for era in eras) == summary["ratified"]

payload = {"treaties": treaties, "annual": annual, "eras": eras, "summary": summary}
template = (timeline_directory / "timeline_template.html").read_text(encoding="utf-8")
assert template.count("/*TIMELINE_DATA*/null") == 1
page = template.replace(
    "/*TIMELINE_DATA*/null", json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
)
(timeline_directory / "indian_treaties.html").write_text(page, encoding="utf-8")
print(json.dumps({"summary": summary, "eras": eras}, indent=1))
