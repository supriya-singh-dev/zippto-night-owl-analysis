from pathlib import Path
import pandas as pd

base = Path(".")
for p in sorted(base.glob("*.csv")):
    df = pd.read_csv(p)
    print(f"\n=== {p.name} | shape={df.shape} | exact_dups={df.duplicated().sum()} ===")
    print("cols:", list(df.columns))
    print(df.head(2).to_string())