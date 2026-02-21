"""Small helper to inspect `features.parquet` contents for debugging."""
from pathlib import Path
import pandas as pd


def main(path: str = "features.parquet"):
    p = Path(path)
    if not p.exists():
        print("No features file at", path)
        return
    df = pd.read_parquet(p)
    print("rows", len(df))
    df = df.sort_values(["symbol", "ingest_ts"]).reset_index(drop=True)
    df["next_price"] = df.groupby("symbol")["price"].shift(-1)
    df["fwd_return"] = (df["next_price"] - df["price"]) / df["price"]
    df2 = df.dropna(subset=["fwd_return"]).copy()
    print("after dropna", len(df2))
    if not df2.empty:
        print(df2[["annotation_id", "label_raw", "price", "next_price", "fwd_return"]])
        y = (df2["label_raw"].astype(str).str.lower() == "buy").astype(int)
        print("target values:", y.tolist())
        print("nunique", y.nunique())
        print("counts\n", y.value_counts())


if __name__ == "__main__":
    main()
