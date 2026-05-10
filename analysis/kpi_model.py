"""
Preply Analysis — KPI Computation Engine

Loads raw Preply CSV export files, cleans & unifies them,
and computes all meaningful KPIs for a tutoring business.
"""

import csv
import os
import json
import math
from collections import defaultdict, Counter
from datetime import datetime, timedelta

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
DATA_FILES = [
    "Preply Earnings 2024.csv",
    "Preply Earnings 2025.csv",
    "Preply Earning 2026 so far.csv",
]


def parse_currency(val):
    """Parse a USD value that might be '-' or empty."""
    if val is None or val.strip() == "-" or val.strip() == "":
        return None
    return float(val.strip())


def load_all_data():
    """Load all CSV files into a unified list of dicts."""
    all_rows = []
    seen = set()
    for fname in DATA_FILES:
        path = os.path.join(DATA_DIR, fname)
        if not os.path.exists(path):
            path = os.path.join(os.path.dirname(__file__), "..", fname)
        if not os.path.exists(path):
            print(f"WARNING: {fname} not found in data/ or project root")
            continue
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # deduplicate by lesson date + student + type
                key = (row["Lesson Date"], row["Student"].strip(), row["Type"])
                if key not in seen:
                    seen.add(key)
                    all_rows.append(row)
    return all_rows


def clean_lesson_date(date_str):
    """Parse '2024-01-13 21:00:00' into a datetime."""
    return datetime.strptime(date_str.strip().split(".")[0], "%Y-%m-%d %H:%M:%S")


def compute_kpis(rows):
    """Compute all KPIs from raw Preply data. Returns a dict."""

    # Separate trials and paid lessons
    trials = []
    paid = []
    for r in rows:
        t = r["Type"].strip()
        earning = parse_currency(r["Earning, USD"])
        if t == "Trial":
            trials.append(r)
        elif t == "Non-trial lesson" and earning is not None:
            paid.append(r)

    # ------------------------------------------------------------------ #
    # 1. REVENUE KPIs
    # ------------------------------------------------------------------ #
    paid_earnings = [parse_currency(r["Earning, USD"]) for r in paid]
    paid_prices = [parse_currency(r["Lesson Price, USD"]) for r in paid]
    paid_payouts = [parse_currency(r["Tutor Payout, %"]) for r in paid]

    total_earnings = sum(paid_earnings)
    avg_earning_per_lesson = total_earnings / len(paid) if paid else 0
    avg_price = sum(paid_prices) / len(paid_prices) if paid_prices else 0
    min_price = min(paid_prices) if paid_prices else 0
    max_price = max(paid_prices) if paid_prices else 0

    # Revenue by month
    monthly = defaultdict(lambda: {"lessons": 0, "earnings": 0.0, "trials": 0, "price_sum": 0.0})
    for r in paid:
        dt = clean_lesson_date(r["Lesson Date"])
        m = dt.strftime("%Y-%m")
        monthly[m]["lessons"] += 1
        monthly[m]["earnings"] += parse_currency(r["Earning, USD"])
        monthly[m]["price_sum"] += parse_currency(r["Lesson Price, USD"])
    for r in trials:
        dt = clean_lesson_date(r["Lesson Date"])
        m = dt.strftime("%Y-%m")
        monthly[m]["trials"] += 1

    revenue_by_month = {}
    for m in sorted(monthly):
        d = monthly[m]
        revenue_by_month[m] = {
            "month": m,
            "lessons": d["lessons"],
            "earnings": round(d["earnings"], 2),
            "trials": d["trials"],
            "avg_price": round(d["price_sum"] / d["lessons"], 2) if d["lessons"] else 0,
            "total_lessons": d["lessons"] + d["trials"],
        }

    # Revenue by year
    yearly = defaultdict(lambda: {"lessons": 0, "earnings": 0.0, "trials": 0})
    for r in paid:
        dt = clean_lesson_date(r["Lesson Date"])
        y = dt.strftime("%Y")
        yearly[y]["lessons"] += 1
        yearly[y]["earnings"] += parse_currency(r["Earning, USD"])
    for r in trials:
        dt = clean_lesson_date(r["Lesson Date"])
        y = dt.strftime("%Y")
        yearly[y]["trials"] += 1

    revenue_by_year = {}
    for y in sorted(yearly):
        d = yearly[y]
        revenue_by_year[y] = {
            "year": y,
            "lessons": d["lessons"],
            "earnings": round(d["earnings"], 2),
            "trials": d["trials"],
        }

    # Weekday/hour analysis
    weekday_hour = defaultdict(lambda: {"lessons": 0, "earnings": 0.0})
    for r in paid:
        dt = clean_lesson_date(r["Lesson Date"])
        key = (dt.weekday(), dt.hour)
        weekday_hour[key]["lessons"] += 1
        weekday_hour[key]["earnings"] += parse_currency(r["Earning, USD"])

    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    heatmap = {}
    for (wd, hr), v in sorted(weekday_hour.items()):
        heatmap[f"{days[wd]}-{hr:02d}"] = {
            "day": days[wd],
            "hour": hr,
            "lessons": v["lessons"],
            "earnings": round(v["earnings"], 2),
        }

    # Peak teaching times
    hour_dist = defaultdict(int)
    for r in paid:
        dt = clean_lesson_date(r["Lesson Date"])
        hour_dist[dt.hour] += 1
    peak_hours = sorted(hour_dist.items(), key=lambda x: -x[1])

    weekday_dist = defaultdict(int)
    for r in paid:
        dt = clean_lesson_date(r["Lesson Date"])
        weekday_dist[dt.weekday()] += 1
    peak_weekdays = sorted(weekday_dist.items(), key=lambda x: -x[1])

    # ------------------------------------------------------------------ #
    # 2. CONVERSION / TRIAL KPIs
    # ------------------------------------------------------------------ #
    trial_count = len(trials)
    paid_count = len(paid)
    total_lessons = trial_count + paid_count
    conversion_rate = paid_count / total_lessons * 100 if total_lessons else 0

    # Conversion by price point
    price_conversion = defaultdict(lambda: {"trials": 0, "paid": 0})
    for r in trials:
        price = parse_currency(r["Lesson Price, USD"])
        if price is not None:
            price_conversion[price]["trials"] += 1
    for r in paid:
        price = parse_currency(r["Lesson Price, USD"])
        if price is not None:
            price_conversion[price]["paid"] += 1

    conversion_by_price = {}
    for price in sorted(price_conversion):
        d = price_conversion[price]
        total = d["trials"] + d["paid"]
        conv = d["paid"] / total * 100 if total else 0
        conversion_by_price[price] = {
            "price": price,
            "trials": d["trials"],
            "paid": d["paid"],
            "total": total,
            "conversion_rate": round(conv, 1),
        }

    # ------------------------------------------------------------------ #
    # 3. PRICING OPTIMIZATION
    # ------------------------------------------------------------------ #
    # What price generates the most revenue per lesson?
    price_stats = defaultdict(lambda: {"lessons": 0, "earnings": 0.0, "students": set()})
    for r in paid:
        price = parse_currency(r["Lesson Price, USD"])
        earning = parse_currency(r["Earning, USD"])
        student = r["Student"].strip()
        price_stats[price]["lessons"] += 1
        price_stats[price]["earnings"] += earning
        price_stats[price]["students"].add(student)

    price_analysis = {}
    for price in sorted(price_stats):
        d = price_stats[price]
        price_analysis[price] = {
            "price": price,
            "lessons": d["lessons"],
            "total_earnings": round(d["earnings"], 2),
            "unique_students": len(d["students"]),
            "avg_earning_per_lesson": round(d["earnings"] / d["lessons"], 2) if d["lessons"] else 0,
        }

    # Which price maximizes total revenue?
    optimal_by_revenue = sorted(price_analysis.values(), key=lambda x: -x["total_earnings"])[:5]
    # Which price maximizes earnings per lesson (after Preply cut)?
    optimal_by_per_lesson = sorted(price_analysis.values(), key=lambda x: -x["avg_earning_per_lesson"])[:5]

    # Price changes over time
    price_over_time = []
    for r in sorted(paid, key=lambda x: clean_lesson_date(x["Lesson Date"])):
        dt = clean_lesson_date(r["Lesson Date"])
        price_over_time.append({
            "date": dt.strftime("%Y-%m-%d"),
            "price": parse_currency(r["Lesson Price, USD"]),
        })

    # ------------------------------------------------------------------ #
    # 4. STUDENT KPIs
    # ------------------------------------------------------------------ #
    student_stats = defaultdict(lambda: {"lessons": 0, "earnings": 0.0, "first_date": None, "last_date": None, "trials": 0, "prices": []})
    for r in paid:
        s = r["Student"].strip()
        dt = clean_lesson_date(r["Lesson Date"])
        student_stats[s]["lessons"] += 1
        student_stats[s]["earnings"] += parse_currency(r["Earning, USD"])
        student_stats[s]["prices"].append(parse_currency(r["Lesson Price, USD"]))
        if student_stats[s]["first_date"] is None or dt < student_stats[s]["first_date"]:
            student_stats[s]["first_date"] = dt
        if student_stats[s]["last_date"] is None or dt > student_stats[s]["last_date"]:
            student_stats[s]["last_date"] = dt
    for r in trials:
        s = r["Student"].strip()
        student_stats[s]["trials"] += 1

    total_unique_students = len(student_stats)

    # Retention: students with 5+ / 10+ / 20+ lessons
    repeat_5 = sum(1 for s in student_stats.values() if s["lessons"] >= 5)
    repeat_10 = sum(1 for s in student_stats.values() if s["lessons"] >= 10)
    repeat_20 = sum(1 for s in student_stats.values() if s["lessons"] >= 20)

    avg_lessons_per_student = sum(s["lessons"] for s in student_stats.values()) / total_unique_students if total_unique_students else 0

    # Average student lifespan (from first to last lesson)
    lifespans = []
    for s in student_stats.values():
        if s["first_date"] and s["last_date"] and s["lessons"] > 1:
            lifespans.append((s["last_date"] - s["first_date"]).days)
    avg_student_lifespan = sum(lifespans) / len(lifespans) if lifespans else 0

    # Student geography
    geo = Counter()
    for r in paid:
        loc = r["Student Location"].strip()
        if loc:
            geo[loc] += 1

    # Top students by revenue
    top_students = sorted(student_stats.items(), key=lambda x: -x[1]["earnings"])[:20]
    top_students_list = []
    for name, stats in top_students:
        top_students_list.append({
            "name": name,
            "lessons": stats["lessons"],
            "earnings": round(stats["earnings"], 2),
            "avg_price": round(sum(stats["prices"]) / len(stats["prices"]), 2) if stats["prices"] else 0,
        })

    # ------------------------------------------------------------------ #
    # 5. RETAINED STUDENTS vs CHURN
    # ------------------------------------------------------------------ #
    # Students still active in last 3 months
    last_dates = sorted(set(clean_lesson_date(r["Lesson Date"]) for r in paid))
    if last_dates:
        three_months_ago = max(last_dates) - timedelta(days=90)
        active_students = set()
        for r in paid:
            dt = clean_lesson_date(r["Lesson Date"])
            if dt >= three_months_ago:
                active_students.add(r["Student"].strip())
        recent_active_count = len(active_students)
    else:
        recent_active_count = 0

    # ------------------------------------------------------------------ #
    # 6. AGGREGATE TOTALS
    # ------------------------------------------------------------------ #
    # Earnings per month
    earnings_per_month = [v["earnings"] for v in revenue_by_month.values()]
    avg_monthly_earnings = sum(earnings_per_month) / len(earnings_per_month) if earnings_per_month else 0
    max_monthly_earnings = max(earnings_per_month) if earnings_per_month else 0
    min_monthly_earnings = min(earnings_per_month) if earnings_per_month else 0

    # Lessons per week (approximate)
    all_dates = [clean_lesson_date(r["Lesson Date"]) for r in paid]
    if all_dates:
        date_range = (max(all_dates) - min(all_dates)).days
        weeks = date_range / 7 if date_range > 0 else 1
        avg_lessons_per_week = len(paid) / weeks
    else:
        avg_lessons_per_week = 0

    # Payout distribution
    payout_dist = Counter()
    for r in paid:
        p = parse_currency(r["Tutor Payout, %"])
        if p is not None:
            payout_dist[p] += 1

    return {
        # --- Revenue ---
        "total_earnings": round(total_earnings, 2),
        "total_paid_lessons": paid_count,
        "total_trials": trial_count,
        "total_lessons": total_lessons,
        "avg_earning_per_lesson": round(avg_earning_per_lesson, 2),
        "avg_lesson_price": round(avg_price, 2),
        "min_price": min_price,
        "max_price": max_price,
        "avg_monthly_earnings": round(avg_monthly_earnings, 2),
        "max_monthly_earnings": round(max_monthly_earnings, 2),
        "min_monthly_earnings": round(min_monthly_earnings, 2),
        "avg_lessons_per_week": round(avg_lessons_per_week, 1),

        # --- Conversion ---
        "conversion_rate": round(conversion_rate, 1),
        "conversion_by_price": list(conversion_by_price.values()),

        # --- Pricing ---
        "price_analysis": list(price_analysis.values()),
        "optimal_prices_by_revenue": optimal_by_revenue,
        "optimal_prices_by_per_lesson": optimal_by_per_lesson,
        "price_over_time": price_over_time,

        # --- Monthly/Yearly ---
        "revenue_by_month": list(revenue_by_month.values()),
        "revenue_by_year": list(revenue_by_year.values()),

        # --- Students ---
        "total_unique_students": total_unique_students,
        "students_with_5plus": repeat_5,
        "students_with_10plus": repeat_10,
        "students_with_20plus": repeat_20,
        "avg_lessons_per_student": round(avg_lessons_per_student, 1),
        "avg_student_lifespan_days": round(avg_student_lifespan, 0),
        "recent_active_students": recent_active_count,
        "top_students": top_students_list,
        "student_geography": dict(geo.most_common(20)),

        # --- Schedule ---
        "heatmap": heatmap,
        "peak_hours": peak_hours,
        "peak_weekdays": peak_weekdays,

        # --- Preply cut ---
        "payout_distribution": dict(payout_dist),

        # --- Raw data summary ---
        "date_range": {
            "start": min(all_dates).strftime("%Y-%m-%d") if all_dates else None,
            "end": max(all_dates).strftime("%Y-%m-%d") if all_dates else None,
        },
    }


def main():
    rows = load_all_data()
    print(f"Loaded {len(rows)} total rows")
    kpis = compute_kpis(rows)
    print(json.dumps(kpis, indent=2, default=str))


if __name__ == "__main__":
    main()