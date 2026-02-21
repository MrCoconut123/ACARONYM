"""Run the full pipeline: export -> feature engineering -> train.

Usage:
    python -m app.run_all --out annotated.jsonl --features features.parquet --model models/baseline.pkl
"""
import argparse
import asyncio
from pathlib import Path

from . import export_jsonl
from . import feature_pipeline
from . import train


async def _export(path: str):
    await export_jsonl.export_annotations(path)


def main(out: str, features: str, model_out: str):
    # 1) export
    print("Exporting annotations to", out)
    asyncio.run(_export(out))

    # 2) feature pipeline
    print("Building features ->", features)
    feature_pipeline.main(out, features)

    # 3) train
    print("Training model ->", model_out)
    train.main(features, model_out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="annotated.jsonl")
    parser.add_argument("--features", default="features.parquet")
    parser.add_argument("--model", dest="model_out", default="models/baseline.pkl")
    args = parser.parse_args()
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.features).parent.mkdir(parents=True, exist_ok=True)
    Path(args.model_out).parent.mkdir(parents=True, exist_ok=True)
    main(args.out, args.features, args.model_out)
