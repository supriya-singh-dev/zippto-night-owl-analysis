"""Zippto Night Owl: clean the orders and answer the 12 questions."""
import pandas as pd

LAUNCH = pd.Timestamp("2026-09-28")  # IST
CITY = {"mumbai": "Mumbai", "bombay": "Mumbai", "bengaluru": "Bengaluru", "bangalore": "Bengaluru",
        "blr": "Bengaluru", "hyderabad": "Hyderabad", "hyd": "Hyderabad",
        "gurugram": "Gurugram", "gurgaon": "Gurugram"}

def clean_city(s):
    return s.str.strip().str.lower().map(CITY)

raw = pd.read_csv("orders.csv")

# Timestamps: rows ending in Z are UTC (+5:30 to get IST); the rest are already IST
is_utc = raw.created_at.str.endswith("Z")
q11 = int(is_utc.sum())
ts = pd.to_datetime(raw.created_at.str.rstrip("Z").str.replace("T", " "))
raw["ts"] = ts + pd.to_timedelta(is_utc * 330, unit="min")
raw["city"] = clean_city(raw.city)

# Duplicates: after fixing time and city, the same order_id is the same order
# (includes exact copies and rows re-sent by legacy_pos)
dedup = raw.drop_duplicates("order_id")
q10 = len(raw) - len(dedup)
clean = dedup[~dedup.is_test]

# Refunds are negative rows with order_id = original id + "-R"
ref = clean[clean.status == "REFUNDED"]
ref_amt = ref.gmv.abs().groupby(ref.order_id.str.replace("-R", "", regex=False)).sum()
orders = clean[clean.status == "DELIVERED"].copy()
orders["refund"] = orders.order_id.map(ref_amt).fillna(0)
q1 = len(orders)

p = orders[orders.ts >= LAUNCH].copy()
p["day_night"] = (p.ts.dt.hour < 4).map({True: "Night", False: "Day"})
p["date"] = p.ts.dt.date
p["on_time"] = p.delivered_minutes <= p.promised_minutes

# Contribution margin (formula from cost_sheet.json notes)
rider = pd.read_csv("cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
p["rider"] = p.ts.dt.hour.map(rider)
p["cm_before_store"] = 0.22 * (p.gmv - p.discount) + p.delivery_fee - p.rider - 7

# Night store cost: every night-enabled store, every night since launch
stores = pd.read_csv("stores.csv")
stores["city"] = clean_city(stores.city)
nights = p.date.nunique()
store_cost = stores[stores.night_enabled].city.value_counts() * nights * 2300

night = p[p.day_night == "Night"]
day = p[p.day_night == "Day"]
q6_day = day.cm_before_store.mean()
q6_night = (night.cm_before_store.sum() - store_cost.sum()) / len(night)
city_cm = ((night.groupby("city").cm_before_store.sum() - store_cost)
           / night.groupby("city").size()).sort_values()

g = p.groupby("day_night")
per_cust = night.groupby("customer_id").size()
exp = pd.read_csv("experiment_assignment.csv")
exp["night_orders"] = exp.customer_id.map(per_cust).fillna(0)
rate = exp.groupby("experiment_group").night_orders.mean()
lift = (rate.free_delivery / rate.control - 1) * 100

net = (p.gmv - p.refund).groupby(p.city).sum().sort_values(ascending=False)
refund_rate = g.refund.sum() / g.gmv.sum() * 100
on_time = g.on_time.mean() * 100
aov = g.gmv.mean()

answers = [
    (1, "Delivered orders, 16 weeks", f"{q1:,}"),
    (2, "Net GMV by city", "; ".join(f"{c} Rs {v:,.0f}" for c, v in net.items())),
    (3, "Night order share", f"{len(night) / len(p) * 100:.2f}%"),
    (4, "AOV", f"Night Rs {aov.Night:.2f}; Day Rs {aov.Day:.2f}"),
    (5, "On-time %", f"Night {on_time.Night:.2f}%; Day {on_time.Day:.2f}%"),
    (6, "Contribution margin per order", f"Night Rs {q6_night:.2f}; Day Rs {q6_day:.2f}"),
    (7, "Worst city per night order", f"{city_cm.index[0]} (Rs {city_cm.iloc[0]:.2f})"),
    (8, "Night repeat rate", f"{(per_cust >= 2).mean() * 100:.2f}%"),
    (9, "Refund rate", f"Night {refund_rate.Night:.2f}%; Day {refund_rate.Day:.2f}%"),
    (10, "Duplicate rows removed", f"{q10:,}"),
    (11, "Raw rows in UTC", f"{q11:,}"),
    (12, "Night orders per assigned user",
     f"Free {rate.free_delivery:.4f}; Control {rate.control:.4f}; lift {lift:.2f}%"),
]
pd.DataFrame(answers, columns=["q", "metric", "answer"]).to_csv("answers.csv", index=False)

# Order-level file for the dashboard (safe to push to GitHub)
p["store_cost"] = 0.0
is_night = p.day_night == "Night"
p.loc[is_night, "store_cost"] = 2300 / p[is_night].groupby(["store_id", "date"]).order_id.transform("size")
p["cm"] = p.cm_before_store - p.store_cost
p["week"] = (p.ts - LAUNCH).dt.days // 7 + 1
p["hour"] = p.ts.dt.hour
p["group"] = p.customer_id.map(exp.set_index("customer_id").experiment_group)
p[["week", "city", "store_id", "hour", "group", "customer_id", "gmv", "refund", "cm", "on_time"]].round(3).to_csv(
    "dashboard_orders.csv.gz", index=False)

for q, m, a in answers:
    print(q, m, "->", a)
