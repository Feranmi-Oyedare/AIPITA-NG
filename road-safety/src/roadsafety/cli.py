"""Command line: roadsafety <stage>.   roadsafety run --date 2026-10-22 runs everything."""
import argparse
import sys

import pandas as pd

from roadsafety import evaluate, forecast, ingest, train, validate


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="roadsafety", description="Nigeria reported road-death forecasting pipeline")
    sub = p.add_subparsers(dest="stage", required=True)
    for name in ("ingest", "validate", "evaluate", "forecast"):
        sub.add_parser(name)
    for name in ("train", "run"):
        sub.add_parser(name).add_argument("--date", help="issue date YYYY-MM-DD (default: today)")
    args = p.parse_args(argv)
    every = args.stage == "run"

    if every or args.stage == "ingest":
        m = ingest.run()
        print(f"[ingest]   {m['rows']} rows, {m['published_quarters']} published quarters, data {m['source_sha256']}")
    if every or args.stage == "validate":
        rep = validate.run()
        print(f"[validate] {len(rep.errors)} errors, {len(rep.warnings)} warnings")
        if not rep.ok:
            print("\n".join("  ERROR: " + e for e in rep.errors))
            return 1                                    # stop: never forecast from bad data
    if every or args.stage == "evaluate":
        pm = evaluate.run()
        best = pm[pm.scenario == "start"].sort_values("MAE").iloc[0]
        print(f"[evaluate] best start-of-quarter MAE: {best['model']} {best['MAE']:.2f}")
    if every or args.stage == "train":
        meta = train.run(args.date)
        print(f"[train]    {meta['model']} as of {meta['issue_date']}, latest data {meta['latest_data_quarter']}")
    if every or args.stage == "forecast":
        outlook, national = forecast.run()
        warned = outlook[outlook.status == "WARNING"].groupby("target_quarter").size()
        print("[forecast]", ", ".join(f"{q}: {n:.0f} deaths, {warned.get(q, 0)} states warned"
                                      for q, n in zip(national.target_quarter, national.forecast)))
    return 0


if __name__ == "__main__":
    sys.exit(main())