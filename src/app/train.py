"""Train a baseline model from features.parquet and run a naive backtest.

Usage:
    python -m app.train --in features.parquet --model_out models/baseline.pkl
"""
import argparse
from pathlib import Path
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, precision_score, recall_score
import joblib


def load_features(path: str) -> pd.DataFrame:
    df = pd.read_parquet(path)
    return df


def prepare_target_and_labels(df: pd.DataFrame) -> pd.DataFrame:
    # compute next-price forward return per symbol
    df = df.sort_values(["symbol", "ingest_ts"]).reset_index(drop=True)
    df["next_price"] = df.groupby("symbol")["price"].shift(-1)
    df["fwd_return"] = (df["next_price"] - df["price"]) / df["price"]
    df = df.dropna(subset=["fwd_return"])

    # binary target: 1 if label_raw indicates a 'buy' action, else 0
    df["target"] = (df["label_raw"].astype(str).str.lower() == "buy").astype(int)
    return df


def train_baseline(df: pd.DataFrame):
    features = ["return_1", "roll_mean_5", "roll_std_5", "hour", "minute"]
    X = df[features].fillna(0.0)
    y = df["target"]

    # if only one class is present, skip training
    if y.nunique() < 2:
        print("Only one class present in target; skipping model training.")
        # return all indices as 'test' and zero scores
        return None, df.index, np.zeros(len(df))

    stratify_arg = None
    if y.nunique() > 1:
        counts = y.value_counts()
        if counts.min() >= 2:
            stratify_arg = y

    X_train, X_test, y_train, y_test, idx_train, idx_test = train_test_split(
        X, y, df.index, test_size=0.2, random_state=42, stratify=stratify_arg
    )

    # If training split doesn't contain both classes, skip training
    if y_train.nunique() < 2:
        print("Training split does not contain both classes; skipping model training.")
        return None, idx_test, np.zeros(len(X_test))

    model = LogisticRegression(max_iter=1000)
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    probs = model.predict_proba(X_test)[:, 1]

    acc = accuracy_score(y_test, preds)
    prec = precision_score(y_test, preds, zero_division=0)
    rec = recall_score(y_test, preds, zero_division=0)

    print(f"Accuracy: {acc:.3f}  Precision: {prec:.3f}  Recall: {rec:.3f}")

    return model, idx_test, probs


def naive_backtest(df: pd.DataFrame, test_idx, probs, model_thresh=0.5):
    # Build trade signals from probabilities: go long when prob > thresh
    test_df = df.loc[test_idx].copy()
    test_df["score"] = probs
    test_df = test_df.sort_index()
    test_df["signal"] = (test_df["score"] > model_thresh).astype(int)

    # PnL when signal==1 is the forward return, else 0
    test_df["pnl"] = test_df["signal"] * test_df["fwd_return"]

    cum_ret = (1 + test_df["pnl"]).cumprod() - 1
    total_return = cum_ret.iloc[-1] if not cum_ret.empty else 0.0
    mean = test_df["pnl"].mean()
    std = test_df["pnl"].std()
    sharpe = (mean / std) * (np.sqrt(252)) if std not in (0.0, None, np.nan) else 0.0

    print(f"Naive backtest total return: {total_return:.4f}, Sharpe ~ {sharpe:.2f}")
    return test_df


def main(in_path: str, model_out: str):
    df = load_features(in_path)
    if df.empty:
        print("No features found at", in_path)
        return

    df = prepare_target_and_labels(df)
    if df.empty:
        print("No usable rows after preparing targets")
        return

    model, test_idx, probs = train_baseline(df)

    Path(model_out).parent.mkdir(parents=True, exist_ok=True)
    if model is not None:
        joblib.dump(model, model_out)
        print("Saved model to", model_out)
    else:
        print("No model was trained; skipping saving.")

    naive_backtest(df, test_idx, probs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="in_path", default="features.parquet")
    parser.add_argument("--model_out", dest="model_out", default="models/baseline.pkl")
    args = parser.parse_args()
    main(args.in_path, args.model_out)
