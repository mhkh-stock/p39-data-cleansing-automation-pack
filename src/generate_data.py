"""P39 — generate the SAMPLE data for Margalla Traders, a fictional
general store in Islamabad that sends its messy sales file EVERY
WEEK, and gets a clean one back every week.

P35 proved the one-off cleansing SERVICE (intake spec + dedupe
rules + dictionary + before/after report on one file). P39 is the
AUTOMATED follow-on: a scheduled pipeline — watch folder -> clean
-> before/after report + run log — where the setup (the rules file
and the dictionary) is done ONCE and every weekly drop runs
through it unchanged. Same tools, different promise: "Send us the
messy file every week, get a clean one back every week."

  data/raw/drops/sales_week1_SAMPLE.csv — Week 1 drop, 2–8 Nov 2026
  data/raw/drops/sales_week2_SAMPLE.csv — Week 2 drop, 9–15 Nov 2026
  data/raw/drops/sales_week3_SAMPLE.csv — Week 3 drop, 16–22 Nov 2026
  data/raw/data_manifest.json          — counts + the planted-defect
                                         list per week (the contract
                                         the checks verify)
  data/standardisation_dictionary.csv  — every canonical value +
                                         variants (shared by all runs)

Planted defects (written into data_manifest.json per week;
src/clean.py must re-find exactly these, no more, no fewer —
src/checks.py proves it). Field-level defects are planted on
DISJOINT rows of each week's base rows, and duplicates are copied
from rows that carry no field defect, so every planted defect is
re-findable on its own. The defect MIX differs by week on purpose:
Week 1 is duplicate-heavy (the first messy drop), Week 2 is
variant-heavy (new spellings arrive), Week 3 is format-heavy
(dates and amounts typed three ways) — so the run-history trend
has something real to show: the store's files get cleaner as the
service settles in.

Seed 39, deterministic: re-running regenerates byte-identical files.
Usage:  python3 src/generate_data.py
"""
import csv
import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DROPS = ROOT / "data" / "raw" / "drops"
RAW = ROOT / "data" / "raw"
DOCS = ROOT / "docs"
SEED = 39

# (week label, first date, last date, base rows, defect counts)
WEEKS = [
    ("week1", date(2026, 11, 2), date(2026, 11, 8), 600, dict(
        exact_duplicate=12, fuzzy_duplicate=5, product_variant=20,
        category_variant=15, city_variant=12, date_format=15,
        amount_as_text=18, qty_as_text=15, phone_format=18,
        email_invalid=8, whitespace=15, missing_qty_price=5,
        negative_qty_return=4)),
    ("week2", date(2026, 11, 9), date(2026, 11, 15), 620, dict(
        exact_duplicate=10, fuzzy_duplicate=4, product_variant=16,
        category_variant=12, city_variant=10, date_format=12,
        amount_as_text=14, qty_as_text=12, phone_format=14,
        email_invalid=6, whitespace=12, missing_qty_price=4,
        negative_qty_return=3)),
    ("week3", date(2026, 11, 16), date(2026, 11, 22), 640, dict(
        exact_duplicate=8, fuzzy_duplicate=3, product_variant=12,
        category_variant=10, city_variant=8, date_format=10,
        amount_as_text=12, qty_as_text=10, phone_format=12,
        email_invalid=5, whitespace=10, missing_qty_price=3,
        negative_qty_return=2)),
]

CHANNELS = ["Store", "Online", "WhatsApp"]
CHANNEL_WEIGHTS = {"Store": 0.52, "Online": 0.33, "WhatsApp": 0.15}

PRODUCTS = [
    # (product, category, base price PKR, qty range)
    ("Basmati Rice 5kg", "Groceries", 1500, (1, 3)),
    ("Atta 10kg", "Groceries", 1150, (1, 3)),
    ("Ghee 5kg", "Groceries", 3400, (1, 2)),
    ("Sugar 5kg", "Groceries", 640, (1, 4)),
    ("Tea 500g", "Groceries", 680, (1, 3)),
    ("Cooking Oil 5L", "Groceries", 2950, (1, 2)),
    ("Smartphone 5G", "Electronics", 52000, (1, 1)),
    ("LED TV 43in", "Electronics", 46000, (1, 1)),
    ("Microwave Oven", "Electronics", 24000, (1, 1)),
    ("Air Cooler", "Electronics", 18500, (1, 1)),
    ("Ceiling Fan", "Electronics", 9200, (1, 2)),
    ("Dinner Set 32pc", "Home & Kitchen", 12500, (1, 2)),
    ("Pressure Cooker", "Home & Kitchen", 6800, (1, 2)),
    ("Non-stick Cookware Set", "Home & Kitchen", 8900, (1, 2)),
    ("Sofa Cover Set", "Home & Kitchen", 4600, (1, 2)),
    ("Curtain Set", "Home & Kitchen", 5200, (1, 2)),
    ("Kurti 2pc", "Clothing", 3800, (1, 2)),
    ("Men Kurta", "Clothing", 3400, (1, 2)),
    ("Winter Shawl", "Clothing", 2600, (1, 2)),
    ("Kids Suit", "Clothing", 2100, (1, 2)),
    ("Formal Shirt", "Clothing", 2800, (1, 2)),
    ("Perfume 100ml", "Beauty & Care", 4200, (1, 2)),
    ("Face Cream", "Beauty & Care", 1800, (1, 3)),
    ("Shampoo 1L", "Beauty & Care", 1150, (1, 3)),
    ("Hair Oil", "Beauty & Care", 950, (1, 3)),
]

CITIES = ["Islamabad", "Rawalpindi", "Lahore", "Peshawar", "Karachi"]
CITY_WEIGHTS = {"Islamabad": 0.45, "Rawalpindi": 0.20, "Lahore": 0.15,
                "Peshawar": 0.10, "Karachi": 0.10}

FIRST_NAMES = ["Ahmed", "Ali", "Bilal", "Fatima", "Ayesha", "Hassan",
               "Usman", "Sara", "Zainab", "Omar", "Maryam", "Hamza",
               "Noor", "Danish", "Sana", "Faisal", "Hira", "Imran",
               "Khadija", "Talha", "Mahnoor", "Saad", "Rabia", "Arslan",
               "Mehwish", "Shahid", "Nadia", "Waqas", "Amna", "Rizwan"]
LAST_NAMES = ["Khan", "Malik", "Ahmed", "Ali", "Hussain", "Raza",
              "Sheikh", "Chaudhry", "Butt", "Qureshi", "Siddiqui",
              "Ansari", "Gill", "Warraich", "Awan", "Abbasi"]

FIELDS = ["sale_id", "sale_date", "order_id", "customer_id",
          "customer_name", "phone", "email", "channel", "product",
          "category", "city", "qty", "unit_price_pkr", "line_amount_pkr"]

DEFECT_KEYS = ["exact_duplicate", "fuzzy_duplicate", "product_variant",
               "category_variant", "city_variant", "date_format",
               "amount_as_text", "qty_as_text", "phone_format",
               "email_invalid", "whitespace", "missing_qty_price",
               "negative_qty_return"]


def product_variants(name):
    out = {name.lower(), name.upper(),
           re.sub(r"\s+", "  ", name),
           name.replace("5kg", "5 KG").replace("10kg", "10 KG")
               .replace("500g", "500 G").replace("5L", "5 L")
               .replace("43in", "43 IN").replace("32pc", "32 PC")
               .replace("2pc", "2 PC").replace("1L", "1 L")
               .replace("100ml", "100 ML")}
    out.discard(name)
    return sorted(v for v in out if v != name)


def category_variants(cat):
    out = {cat.lower(), cat.upper(), cat + " ",
           cat.replace("&", "and")}
    out.discard(cat)
    return sorted(v for v in out if v != cat)


def city_variants(city):
    out = {city.lower(), city.upper(), city + " "}
    out.discard(city)
    return sorted(v for v in out if v != city)


def build_dictionary():
    rows = []
    for name, cat, _price, _q in PRODUCTS:
        rows.append(("product", name, name))
        for v in product_variants(name):
            rows.append(("product", v, name))
    for cat in sorted({c for _n, c, _p, _q in PRODUCTS}):
        rows.append(("category", cat, cat))
        for v in category_variants(cat):
            rows.append(("category", v, cat))
    for city in CITIES:
        rows.append(("city", city, city))
        for v in city_variants(city):
            rows.append(("city", v, city))
    return rows


def messy_amount(amount):
    s = f"{amount:,.2f}"
    if s.endswith(".00"):
        s = s[:-3]
    return s


def build_week(rng, week, first, last, n_base, counts, dict_lookup,
               prod_pool, cat_pool, city_pool, customers):
    """Generate one weekly drop. Returns (messy_rows, defects, lines)."""
    days = (last - first).days + 1
    lines = []
    order_seq = 0
    made = 0
    while made < n_base:
        n_lines = 1 if rng.random() < 0.45 else (2 if rng.random() < 0.75 else 3)
        n_lines = min(n_lines, n_base - made)
        order_seq += 1
        order_id = f"ORD-{week.upper()}-{order_seq:04d}"
        cust = rng.choice(customers)
        channel = rng.choices(
            CHANNELS, weights=[CHANNEL_WEIGHTS[c] for c in CHANNELS])[0]
        prods = rng.sample(PRODUCTS, n_lines)
        for name, cat, price, (qlo, qhi) in prods:
            qty = rng.randint(qlo, qhi)
            unit_price = round(price * rng.uniform(0.92, 1.10))
            amount = round(qty * unit_price, 2)
            lines.append({
                "sale_id": f"{week.upper()}-{len(lines) + 1:04d}",
                "sale_date": (first + timedelta(days=rng.randint(0, days - 1))
                              ).isoformat(),
                "order_id": order_id,
                "customer_id": cust["customer_id"],
                "customer_name": cust["customer_name"],
                "phone": cust["phone"],
                "email": cust["email"],
                "channel": channel,
                "product": name,
                "category": cat,
                "city": cust["city"],
                "qty": qty,
                "unit_price_pkr": unit_price,
                "line_amount_pkr": amount,
            })
            made += 1
    lines.sort(key=lambda l: (l["sale_date"], l["sale_id"]))
    for i, ln in enumerate(lines):
        ln["sale_id"] = f"{week.upper()}-{i + 1:04d}"
    assert len(lines) == n_base

    idx = list(range(n_base))
    rng.shuffle(idx)
    pos = 0

    def take(n):
        nonlocal pos
        s = idx[pos:pos + n]
        pos += n
        return s

    missing_idx = take(counts["missing_qty_price"])
    negative_idx = take(counts["negative_qty_return"])
    product_idx = take(counts["product_variant"])
    category_idx = take(counts["category_variant"])
    city_idx = take(counts["city_variant"])
    date_idx = take(counts["date_format"])
    amount_idx = take(counts["amount_as_text"])
    qty_idx = take(counts["qty_as_text"])
    phone_idx = take(counts["phone_format"])
    email_idx = take(counts["email_invalid"])
    ws_idx = take(counts["whitespace"])
    clean_pool = idx[pos:]

    defects = {k: [] for k in DEFECT_KEYS}
    messy = [dict(ln) for ln in lines]

    for i in missing_idx:
        ln = lines[i]
        defects["missing_qty_price"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "qty / line_amount_pkr",
            "raw_value": "qty blank; line_amount_pkr blank",
            "action": "quarantined — never invented"})
        messy[i]["qty"] = ""
        messy[i]["line_amount_pkr"] = ""

    for i in negative_idx:
        ln = lines[i]
        neg_qty = -rng.randint(1, 2)
        neg_amount = round(neg_qty * ln["unit_price_pkr"], 2)
        defects["negative_qty_return"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "qty", "raw_value": f"qty {neg_qty}",
            "action": "kept as a return, flagged return_flag=1"})
        messy[i]["qty"] = neg_qty
        messy[i]["line_amount_pkr"] = neg_amount

    for i in product_idx:
        ln = lines[i]
        variant = rng.choice(prod_pool[ln["product"]])
        assert dict_lookup[("product", variant)] == ln["product"]
        defects["product_variant"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "product", "raw_value": variant,
            "canonical_value": ln["product"]})
        messy[i]["product"] = variant

    for i in category_idx:
        ln = lines[i]
        variant = rng.choice(cat_pool[ln["category"]])
        assert dict_lookup[("category", variant)] == ln["category"]
        defects["category_variant"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "category", "raw_value": variant,
            "canonical_value": ln["category"]})
        messy[i]["category"] = variant

    for i in city_idx:
        ln = lines[i]
        variant = rng.choice(city_pool[ln["city"]])
        assert dict_lookup[("city", variant)] == ln["city"]
        defects["city_variant"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "city", "raw_value": variant,
            "canonical_value": ln["city"]})
        messy[i]["city"] = variant

    for j, i in enumerate(date_idx):
        ln = lines[i]
        d = date.fromisoformat(ln["sale_date"])
        new_date = (d.strftime("%d/%m/%Y") if j % 2 == 0
                    else d.strftime("%d %b %Y"))
        defects["date_format"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "sale_date", "raw_value": new_date,
            "canonical_value": ln["sale_date"],
            "format": "DD/MM/YYYY" if j % 2 == 0 else "D Mon YYYY"})
        messy[i]["sale_date"] = new_date

    for i in amount_idx:
        ln = lines[i]
        style = "rs" if ln["line_amount_pkr"] < 1000 else rng.choice(
            ["rs", "comma"])
        raw = ("Rs. " + messy_amount(ln["line_amount_pkr"]) if style == "rs"
               else messy_amount(ln["line_amount_pkr"]))
        defects["amount_as_text"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "line_amount_pkr", "raw_value": raw,
            "canonical_value": ln["line_amount_pkr"]})
        messy[i]["line_amount_pkr"] = raw

    for i in qty_idx:
        ln = lines[i]
        raw = f"{ln['qty']} pcs"
        defects["qty_as_text"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "qty", "raw_value": raw,
            "canonical_value": ln["qty"]})
        messy[i]["qty"] = raw

    for i in phone_idx:
        ln = lines[i]
        digits = ln["phone"].replace("-", "")
        style = rng.choice(["plain", "plus92", "spaces", "dots"])
        if style == "plain":
            raw = digits
        elif style == "plus92":
            raw = "+92 " + digits[1:4] + " " + digits[4:]
        elif style == "spaces":
            raw = digits[:4] + " " + digits[4:]
        else:
            raw = digits[:4] + "." + digits[4:]
        defects["phone_format"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "phone", "raw_value": raw,
            "canonical_value": ln["phone"]})
        messy[i]["phone"] = raw

    bad_emails = ["ahmed@", "no-email", "ali.gmail.com", "sara@@mail.com",
                  "usman#mail.com", "fatima mail.com", "hassan@.com",
                  "@gmail.com", "ayesha@gmail", "bilal.khan@gmail,com"]
    for j, i in enumerate(email_idx):
        ln = lines[i]
        raw = "" if j < 5 else bad_emails[j - 5]
        defects["email_invalid"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "email",
            "raw_value": raw if raw else "(blank)",
            "action": "blank in the clean file — an email is never invented"})
        messy[i]["email"] = raw

    for i in ws_idx:
        ln = lines[i]
        raw = rng.choice([" " + ln["customer_name"],
                          ln["customer_name"] + " ",
                          " " + ln["customer_name"] + " "])
        defects["whitespace"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "customer_name", "raw_value": repr(raw),
            "canonical_value": ln["customer_name"]})
        messy[i]["customer_name"] = raw

    dup_sources = rng.sample(clean_pool, counts["exact_duplicate"]
                             + counts["fuzzy_duplicate"])
    exact_sources = dup_sources[:counts["exact_duplicate"]]
    fuzzy_sources = dup_sources[counts["exact_duplicate"]:]
    for i in exact_sources:
        ln = lines[i]
        defects["exact_duplicate"].append({
            "sale_id": ln["sale_id"], "week": week,
            "field": "(whole row)",
            "raw_value": "identical copy of the same sale_id",
            "action": "removed — first occurrence kept"})
        messy.append(dict(messy[i]))
    for k, i in enumerate(fuzzy_sources):
        ln = lines[i]
        variant = rng.choice(prod_pool[ln["product"]])
        d = date.fromisoformat(ln["sale_date"])
        new_id = f"{week.upper()}-D{k + 1:03d}"
        row = dict(messy[i])
        row["sale_id"] = new_id
        row["sale_date"] = d.strftime("%d/%m/%Y")
        row["product"] = variant
        row["customer_name"] = ln["customer_name"].lower()
        row["line_amount_pkr"] = "Rs. " + messy_amount(ln["line_amount_pkr"])
        defects["fuzzy_duplicate"].append({
            "sale_id": new_id, "week": week,
            "field": "(whole row)",
            "raw_value": f"same sale as {ln['sale_id']} "
                         f"(order {ln['order_id']}), different casing/spacing",
            "action": "removed — first occurrence kept",
            "original_sale_id": ln["sale_id"]})
        messy.append(row)

    return messy, defects, lines


def parse_amount(v):
    if v == "" or v is None:
        return None
    return float(str(v).replace("Rs.", "").replace(",", "").strip())


def main():
    rng = random.Random(SEED)
    DROPS.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    dictionary = build_dictionary()
    dict_lookup = {(f, v): c for f, v, c in dictionary}
    prod_pool = {name: product_variants(name)
                 for name, _c, _p, _q in PRODUCTS}
    cat_pool = {c: category_variants(c)
                for c in sorted({c for _n, c, _p, _q in PRODUCTS})}
    city_pool = {c: city_variants(c) for c in CITIES}

    customers = []
    for i in range(1, 401):
        fn = rng.choice(FIRST_NAMES)
        ln = rng.choice(LAST_NAMES)
        customers.append({
            "customer_id": f"CUST-{i:03d}",
            "customer_name": f"{fn} {ln}",
            "phone": f"03{rng.randint(10, 99)}-{rng.randint(1000000, 9999999)}",
            "email": f"{fn.lower()}.{ln.lower()}{i}@gmail.com",
            "city": rng.choices(CITIES,
                                weights=[CITY_WEIGHTS[c] for c in CITIES])[0],
        })

    manifest_weeks = {}
    totals = {"rows_in_file": 0, "base_sale_lines": 0,
              "duplicates_removed": 0, "total_defects": 0,
              "rows_quarantined": 0, "rows_clean": 0,
              "revenue_before_pkr": 0.0, "revenue_after_pkr": 0.0,
              "duplicate_revenue_pkr": 0.0}
    for k in DEFECT_KEYS:
        totals[k] = 0

    for week, first, last, n_base, counts in WEEKS:
        messy, defects, lines = build_week(
            rng, week, first, last, n_base, counts, dict_lookup,
            prod_pool, cat_pool, city_pool, customers)
        with open(DROPS / f"sales_{week}_SAMPLE.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(messy)

        rev_before = round(sum(a for a in (parse_amount(r["line_amount_pkr"])
                                           for r in messy)
                               if a is not None), 2)
        kept_ids = {ln["sale_id"] for ln in lines} - {
            d["sale_id"] for d in defects["missing_qty_price"]}
        rev_after = 0.0
        for j, row in enumerate(messy[:n_base]):
            if lines[j]["sale_id"] in kept_ids:
                a = parse_amount(row["line_amount_pkr"])
                if a is not None:
                    rev_after += a
        rev_after = round(rev_after, 2)
        dup_rev = round(sum(parse_amount(r["line_amount_pkr"])
                            for r in messy[n_base:]), 2)
        week_counts = {
            "rows_in_file": len(messy),
            "base_sale_lines": len(lines),
            "rows_quarantined": len(defects["missing_qty_price"]),
            "rows_clean": len(lines) - len(defects["missing_qty_price"]),
            "total_defects": sum(len(v) for v in defects.values()),
        }
        for k in DEFECT_KEYS:
            week_counts[k] = len(defects[k])
        week_counts["duplicates_removed"] = (len(defects["exact_duplicate"])
                                             + len(defects["fuzzy_duplicate"]))
        week_counts["field_defect_rows"] = sum(
            len(defects[k]) for k in DEFECT_KEYS
            if k not in ("exact_duplicate", "fuzzy_duplicate"))
        manifest_weeks[week] = {
            "dates": f"{first.isoformat()} to {last.isoformat()}",
            "planted_defects": defects,
            "counts": week_counts,
            "totals": {
                "revenue_before_pkr": rev_before,
                "revenue_after_pkr": rev_after,
                "duplicate_revenue_pkr": dup_rev,
                "revenue_bridge_check_pkr": round(rev_before - dup_rev, 2),
            },
        }
        for k in ("rows_in_file", "base_sale_lines", "duplicates_removed",
                  "total_defects", "rows_quarantined", "rows_clean"):
            totals[k] += week_counts[k]
        for k in DEFECT_KEYS:
            totals[k] += len(defects[k])
        totals["revenue_before_pkr"] = round(
            totals["revenue_before_pkr"] + rev_before, 2)
        totals["revenue_after_pkr"] = round(
            totals["revenue_after_pkr"] + rev_after, 2)
        totals["duplicate_revenue_pkr"] = round(
            totals["duplicate_revenue_pkr"] + dup_rev, 2)
        print(f"{week}: {len(messy)} rows in file ({n_base} base + "
              f"{week_counts['duplicates_removed']} duplicates), "
              f"{week_counts['total_defects']} defects planted, "
              f"revenue PKR {rev_before:,.2f} -> PKR {rev_after:,.2f}")

    with open(ROOT / "data" / "standardisation_dictionary.csv", "w",
              newline="") as f:
        w = csv.writer(f)
        w.writerow(["field", "raw_variant", "canonical_value"])
        w.writerows(dictionary)

    manifest = {
        "seed": SEED,
        "scenario": "Margalla Traders — fictional general store, "
                    "Islamabad (SAMPLE)",
        "service": "P39 Data Cleansing Automation Pack — the scheduled "
                   "pipeline: watch folder -> clean -> before/after "
                   "report + run log (P35 proved the one-off service).",
        "weeks": manifest_weeks,
        "counts": totals,
        "totals": {
            "revenue_before_pkr": totals["revenue_before_pkr"],
            "revenue_after_pkr": totals["revenue_after_pkr"],
            "duplicate_revenue_pkr": totals["duplicate_revenue_pkr"],
            "revenue_bridge_check_pkr": round(
                totals["revenue_before_pkr"]
                - totals["duplicate_revenue_pkr"], 2),
            "dictionary_rows": len(dictionary),
        },
    }
    with open(RAW / "data_manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)

    FIELD_PLURALS = {"product": "Products", "category": "Categories",
                     "city": "Cities"}
    doc_lines = [
        "# Standardisation dictionary — Margalla Traders (SAMPLE)",
        "",
        "Every canonical value the cleaner maps to, and every messy",
        "spelling it accepts. The cleaner reads the machine-readable",
        "version, `data/standardisation_dictionary.csv` — this document",
        "is the human-readable copy of the same table, generated from",
        "the same source, so the two can never disagree. The dictionary",
        "is SHARED by all three weekly runs: it is set up once, in",
        "`config/cleaning_rules.yaml`, and every run uses it unchanged.",
        "",
        "Rule: a value is canonical when it appears exactly as listed",
        "under **Canonical**. Anything else in the **Accepted variants**",
        "column is rewritten to the canonical value and logged in",
        "`outputs/cleaning_decisions.csv`. A value in none of the lists",
        "is quarantined, never guessed.",
        "",
    ]
    for field in ("product", "category", "city"):
        doc_lines.append(f"## {FIELD_PLURALS[field]}")
        doc_lines.append("")
        doc_lines.append("| Canonical | Accepted variants |")
        doc_lines.append("|---|---|")
        canon = sorted({c for f, _v, c in dictionary if f == field})
        for c in canon:
            variants = sorted(v for f, v, cc in dictionary
                              if f == field and cc == c and v != c)
            doc_lines.append(f"| {c} | " + "; ".join(f"`{v}`" for v in variants)
                             + " |")
        doc_lines.append("")
    doc_lines.append("## What the dictionary does NOT do")
    doc_lines.append("")
    doc_lines.append("- It never invents a value: a missing email stays blank,")
    doc_lines.append("  a missing qty/price quarantines the row.")
    doc_lines.append("- It never merges two different products: variants are")
    doc_lines.append("  spellings of the same product, not near-matches.")
    doc_lines.append("- It never changes a number: amounts and quantities are")
    doc_lines.append("  parsed, not re-typed — `Rs. 1,500` becomes 1500,")
    doc_lines.append("  never a different figure.")
    doc_lines.append("")
    (DOCS / "standardisation_dictionary.md").write_text("\n".join(doc_lines))

    print(f"total defects planted: {totals['total_defects']}")
    print(f"revenue before PKR {totals['revenue_before_pkr']:,.2f} | "
          f"after PKR {totals['revenue_after_pkr']:,.2f} | "
          f"duplicates PKR {totals['duplicate_revenue_pkr']:,.2f}")
    print(f"dictionary rows: {len(dictionary)}")


if __name__ == "__main__":
    main()
