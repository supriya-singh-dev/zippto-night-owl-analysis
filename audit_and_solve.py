import json
from pathlib import Path
import pandas as pd

base = Path(".")

with open(base / "cost_sheet.json", "r", encoding="utf-8") as f:
    print("=== cost_sheet.json ===")
    print(json.dumps(json.load(f), indent=2))

csv_files = sorted(base.glob("*.csv"))
for p in csv_files:
    df = pd.read_csv(p)
    print(f"\n=== {p.name} | shape={df.shape} | exact_dup_rows={df.duplicated().sum()} ===")
    print("columns:", list(df.columns))
    print("nulls:", df.isna().sum().to_dict())
    print(df.head(3))