"""Create feature dataset from exported annotated JSONL.

Usage:
    python -m app.feature_pipeline --in annotated.jsonl --out features.parquet

This script produces a Parquet file with engineered features per annotated row.
"""
import argparse
import json
from pathlib import Path
import pandas as pd


def load_jsonl(path: str) -> pd.DataFrame:
    rows = []
    with open(path, "r", encoding="utf-8-sig") as fh:
        for line in fh:
            if not line.strip():
                continue
            obj = json.loads(line)
            # flatten raw payload if it has numeric fields
            raw = obj.get("raw") or {}
            price = None
            try:
                price = raw.get("price") if isinstance(raw, dict) else None
            except Exception:
                price = None
            rows.append({
                "annotation_id": obj.get("annotation_id"),
                "raw_event_id": obj.get("raw_event_id"),
                "symbol": obj.get("symbol"),
                "event_type": obj.get("event_type"),
                "label": obj.get("label"),
                "note": obj.get("note"),
                "ingest_ts": obj.get("ingest_ts"),
                "price": price,
            })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["ingest_ts"] = pd.to_datetime(df["ingest_ts"])
    return df


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    # sort and group
    df = df.sort_values(["symbol", "ingest_ts"]).reset_index(drop=True)

    # basic time features
    df["hour"] = df["ingest_ts"].dt.hour
    df["minute"] = df["ingest_ts"].dt.minute

    # price-based features: forward/backward returns per symbol
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["price_lag1"] = df.groupby("symbol")["price"].shift(1)
    df["return_1"] = (df["price"] - df["price_lag1"]) / df["price_lag1"]

    # rolling features over last 5 events per symbol
    df["roll_mean_5"] = df.groupby("symbol")["price"].rolling(5, min_periods=1).mean().reset_index(0, drop=True)
    df["roll_std_5"] = df.groupby("symbol")["price"].rolling(5, min_periods=1).std().reset_index(0, drop=True)

    # fill NaNs
    df["return_1"] = df["return_1"].fillna(0.0)
    df["roll_mean_5"] = df["roll_mean_5"].fillna(df["price"].ffill().bfill())
    df["roll_std_5"] = df["roll_std_5"].fillna(0.0)

    # label encode simple labels into integers (preserve original)
    df["label_raw"] = df["label"]
    df["label_enc"] = pd.factorize(df["label"].astype(str))[0]

    # drop columns we don't need
    out_cols = [
        "annotation_id",
        "raw_event_id",
        "symbol",
        "ingest_ts",
        "price",
        "price_lag1",
        "return_1",
        "roll_mean_5",
        "roll_std_5",
        "hour",
        "minute",
        "label_raw",
        "label_enc",
    ]
    return df[out_cols]


def main(in_path: str, out_path: str):
    df = load_jsonl(in_path)
    if df.empty:
        print("No data found in", in_path)
        return
    feats = engineer_features(df)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    feats.to_parquet(out_path, index=False)
    print("Wrote features to", out_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="in_path", default="annotated.jsonl")
    parser.add_argument("--out", dest="out_path", default="features.parquet")
    args = parser.parse_args()
    main(args.in_path, args.out_path)
