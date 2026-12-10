"""Stage - evaluate: run the backtest, score every model, log the metrics."""
import json
from datetime import datetime, timezone

import pandas as pd

from roadsafety.backtest import default_models, release_lookup, run_backtest
from roadsafety.config import load_config
from roadsafety.metrics import point_metrics, test_set, warning_metrics


def run(cfg: dict | None = None) -> pd.DataFrame:
    cfg = cfg or load_config()
    proc, art = cfg["paths"]["processed"], cfg["paths"]["artifacts"]
    art.mkdir(parents=True, exist_ok=True)
    panel = pd.read_csv(proc / "panel.csv")
    release = pd.read_csv(proc / "release_dates.csv")
    bt, wc = cfg["backtest"], cfg["warnings"]

    models = default_models()
    names = [m.name for m in models]
    F = run_backtest(panel, release, models, bt["scenarios"], bt["first_target"])
    E = test_set(F, names, bt["eval_start"], bt["eval_end"])
    pm = point_metrics(E, names)
    published = sorted(panel.loc[panel["has_crash_data"], "period"].unique())
    wm = warning_metrics(F, E, published, release_lookup(release), cutoffs=wc["cutoffs"],
                         threshold=wc["surge_threshold"], min_past=wc["min_past_errors"])

    F.to_csv(art / "backtest_forecasts.csv", index=False)
    E.to_csv(art / "backtest_test_set.csv", index=False)
    pm.to_csv(art / "metrics.csv", index=False)
    wm.to_csv(art / "warning_metrics.csv", index=False)
    manifest = json.loads((proc / "manifest.json").read_text())
    (art / "metrics.json").write_text(json.dumps({
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_sha256": manifest["source_sha256"],
        "test_state_quarters": int(len(E[E.scenario == "start"])),
        "mae_start": pm[pm.scenario == "start"].set_index("model")["MAE"].round(3).to_dict(),
    }, indent=2))
    return pm


if __name__ == "__main__":
    pd.set_option("display.width", 160)
    pm = run()
    print(pm[pm.scenario == "start"].round(3).to_string(index=False))
    print(pd.read_csv(load_config()["paths"]["artifacts"] / "warning_metrics.csv").round(2).to_string(index=False))