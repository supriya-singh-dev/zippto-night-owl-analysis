"""Data quality, unit economics, experiment readout and bonus (brief items M1, M2, M4)."""
from math import erfc, sqrt
import pandas as pd
import solve_night_owl as s

raw, p = s.raw, s.p
base = pd.read_csv("orders.csv")

# M1: data quality, rows affected
spelling = (base.city != s.clean_city(base.city)).sum()
exact = base.duplicated().sum()
dq = pd.DataFrame([
    ("Exact duplicate rows", exact, "dropped"),
    ("Same order re-sent by legacy_pos", s.q10 - exact, "dropped by order_id"),
    ("City spelled differently", spelling, "mapped to 4 cities"),
    ("UTC timestamps", s.q11, "+5:30 to IST"),
    ("Test orders after dedup", s.dedup.is_test.sum(), "dropped"),
    ("Refund rows (negative)", len(s.ref), "linked by order_id-R"),
    ("Cancelled orders after cleaning", (s.clean.status == "CANCELLED").sum(), "excluded"),
], columns=["issue", "rows", "fix"])
counts = f"Raw rows {len(raw):,} > unique orders {len(s.dedup):,} > non-test {len(s.clean):,} > delivered {s.q1:,}"

# M2: margin per order by hour band and city (night store cost included)
bands = pd.cut(p.hour, [-1, 3, 7, 11, 15, 19, 23], labels=["00-04", "04-08", "08-12", "12-16", "16-20", "20-24"])
m2 = p.pivot_table(index=bands, columns="city", values="cm", aggfunc="mean", observed=True).round(2)
m2["All"] = p.groupby(bands, observed=True).cm.mean().round(2)

# M4: experiment
u = s.exp.set_index("customer_id")[["experiment_group"]].copy()
night = p[p.day_night == "Night"]
g = night.groupby("customer_id")
u["converted"] = (g.size().reindex(u.index).fillna(0) > 0).astype(float)
u["frequency"] = g.size().reindex(u.index).fillna(0)
u["aov"] = g.gmv.mean()  # only users with a night order
u["margin"] = g.cm_before_store.sum().reindex(u.index).fillna(0)
u["day_orders"] = p[p.day_night == "Day"].groupby("customer_id").size().reindex(u.index).fillna(0)
pre = s.orders[s.orders.ts < s.LAUNCH].groupby("customer_id")
u["pre_orders"] = pre.size().reindex(u.index).fillna(0)
u["pre_aov"] = pre.gmv.mean()

def compare(frame, col):
    f, c = (frame[frame.experiment_group == x][col].dropna() for x in ("free_delivery", "control"))
    diff = f.mean() - c.mean()
    se = sqrt(f.var() / len(f) + c.var() / len(c))
    return (col, round(c.mean(), 4), round(f.mean(), 4), round(diff, 4),
            f"{diff - 1.96 * se:.4f} to {diff + 1.96 * se:.4f}", "<0.0001" if erfc(abs(diff / se) / sqrt(2)) < 0.0001 else f"{erfc(abs(diff / se) / sqrt(2)):.4f}")

cols = ["metric", "control", "free", "diff", "95% CI", "p"]
balance = pd.DataFrame([compare(u, c) for c in ["pre_orders", "pre_aov"]], columns=cols)
n = u.experiment_group.value_counts()
srm_p = erfc(abs(n.iloc[0] - n.iloc[1]) / sqrt(n.sum()) / sqrt(2))
customers = pd.read_csv("customers.csv").set_index("customer_id")
customers["city"] = s.clean_city(customers.city)
city_mix = (pd.crosstab(customers.city, s.exp.set_index("customer_id").experiment_group, normalize="columns") * 100).round(2)
effects = pd.DataFrame([compare(u, c) for c in ["converted", "frequency", "aov", "margin", "day_orders"]], columns=cols)

# Novelty: lift in night orders per user, week by week
weekly = []
for w in range(1, 9):
    u["wk"] = night[night.week == w].groupby("customer_id").size().reindex(u.index).fillna(0)
    r = compare(u, "wk")
    weekly.append((w, r[1], r[2], f"{(r[2] / r[1] - 1) * 100:.1f}%", r[4]))
weekly = pd.DataFrame(weekly, columns=["week", "control", "free", "lift", "95% CI of diff"])

# What if nobody got free delivery? Scale the control group to all assigned users
ctrl = u[u.experiment_group == "control"]
store_total = p.store_cost.sum()
no_free = ctrl.margin.mean() * len(u) - store_total
actual = night.cm.sum()

# Bonus: night users' day orders, and a simple 4-week forecast
is_night_user = p.customer_id.isin(night.customer_id)
day = p[p.day_night == "Day"]
all_users = u.index
night_users = all_users[u.converted == 1]
day_by_type = (day.groupby("customer_id").size().reindex(all_users).fillna(0).groupby(u.converted).mean())
pre_by_type = u.groupby("converted").pre_orders.mean()
w = night.groupby("week").size()
forecast = round(w.tail(4).mean())

if __name__ == "__main__":
    for name, t in [("M1", dq), ("M2", m2), ("Balance", balance), ("City mix %", city_mix),
                    ("Effects", effects), ("Weekly", weekly)]:
        print(f"\n== {name}\n{t.to_string()}")
    print(counts)
    print("sample ratio p", round(srm_p, 3), "| night result actual", round(actual), "without free delivery", round(no_free))
    print("day orders per user (0=no night order, 1=night user)", day_by_type.round(3).to_dict(),
          "| same users before launch", pre_by_type.round(3).to_dict())
    print("forecast night orders per week, next 4 weeks:", forecast)
