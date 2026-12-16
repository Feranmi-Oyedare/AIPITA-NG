"""Nigeria Road Safety Outlook - dashboard.   Run locally: streamlit run dashboard/app.py
Reads the Outlook that the scheduled GitHub Actions job publishes to road-safety/published/,
so it keeps working even when the API is asleep."""
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

PUBLISHED = Path(__file__).resolve().parents[1] / "published"
API_URL = "https://roadsafety-api.onrender.com"   # paste your Render URL here after deploying the API, e.g. https://roadsafety-api.onrender.com
REPO_URL = "https://github.com/Feranmi-Oyedare/AIPITA-NG/tree/main/road-safety"
STATUS_COLOURS = {"WARNING": "#c0392b", "No warning": "#2e86c1", "Insufficient data": "#aab7b8"}

st.set_page_config(page_title="Nigeria Road Safety Outlook", page_icon="🚦", layout="wide")


@st.cache_data
def load():
    outlook = pd.read_csv(PUBLISHED / "outlook.csv")
    national = pd.read_csv(PUBLISHED / "outlook_national.csv")
    meta = json.loads((PUBLISHED / "outlook_meta.json").read_text())
    metrics = json.loads((PUBLISHED / "metrics.json").read_text())
    return outlook, national, meta, metrics


def table(df: pd.DataFrame) -> pd.DataFrame:
    """Readable version of the Outlook rows."""
    return pd.DataFrame({
        "State": df["state"],
        "Forecast": df["forecast"].round(0),
        "80% range": [f"{lo:.0f} – {hi:.0f}" for lo, hi in zip(df["range_low"], df["range_high"])],
        "Usual level": df["usual_level"].round(1),
        "Chance of surge %": (df["surge_probability"] * 100).round(0),
        "Status": df["status"],
        "Note": ["small numbers" if s else "" for s in df["small_numbers"]],
    })


outlook, national, meta, metrics = load()

st.title("Nigeria Road Safety Outlook")
st.caption(f"Forecasts of **reported** road-crash deaths by state · issued {meta['issue_date']} · "
           f"latest NBS data: {meta['latest_data_quarter']} · model: {meta['model']}")
st.info("These are deaths that will be **recorded** by FRSC/NBS, not all road deaths: the WHO estimated "
        "about 36,700 road deaths in Nigeria in 2021, against 6,205 reported.", icon="ℹ️")

quarter = st.radio("Quarter", national["target_quarter"].tolist(), horizontal=True)
q = outlook[outlook["target_quarter"] == quarter]
nat = national.set_index("target_quarter").loc[quarter]
warned = q[q["status"] == "WARNING"]

c1, c2, c3 = st.columns(3)
c1.metric("National forecast (reported deaths)", f"{nat['forecast']:,.0f}")
c2.metric("80% range", f"{nat['range_low']:,.0f} – {nat['range_high']:,.0f}")
c3.metric("States warned of a surge", f"{len(warned)} of {q['state'].nunique()}")

st.subheader("Surge warnings")
st.caption("A surge means reported deaths more than 20% above the state's usual level (the average of its last "
           "three same-quarter values). A state is warned when the chance of a surge is at least 65%.")
if warned.empty:
    st.write("No state is warned for this quarter.")
else:
    st.dataframe(table(warned.sort_values("surge_probability", ascending=False)), hide_index=True)

st.subheader("Forecast by state")
order = q.sort_values("forecast", ascending=False)["state"].tolist()
y = alt.Y("state:N", sort=order, title=None)
ranges = alt.Chart(q).mark_rule(strokeWidth=3, opacity=0.45).encode(
    y=y, x=alt.X("range_low:Q", title="Reported deaths (dot = forecast, line = 80% range)"), x2="range_high:Q")
points = alt.Chart(q).mark_circle(size=80, opacity=1).encode(
    y=y, x="forecast:Q",
    color=alt.Color("status:N", scale=alt.Scale(domain=list(STATUS_COLOURS), range=list(STATUS_COLOURS.values())),
                    legend=alt.Legend(title=None, orient="top")),
    tooltip=["state", alt.Tooltip("forecast:Q", format=".0f"), alt.Tooltip("usual_level:Q", format=".1f"),
             alt.Tooltip("surge_probability:Q", format=".0%"), "status"])
st.altair_chart((ranges + points).properties(height=22 * len(order)))

with st.expander("All states (table and download)"):
    st.dataframe(table(q), hide_index=True)
    st.download_button("Download this quarter as CSV", q.to_csv(index=False), f"outlook_{quarter}.csv", "text/csv")

st.subheader("How accurate is it?")
st.write(f"Real-time backtest on {metrics['test_state_quarters']} state-quarters (Q1 2023 – Q1 2026): every "
         "forecast used only NBS data that had been published on its issue date. "
         "MAE = average error in reported deaths per state-quarter.")
mae = pd.Series(metrics["mae_start"]).sort_values().round(2)
st.dataframe(mae.rename_axis("Model").reset_index(name="MAE"), hide_index=True)
st.caption("Tier 1 (all quarters) was identified on the test quarters and is exploratory. "
           "Among models chosen in advance, Tier 2 is the most accurate.")

links = [f"[Code and method]({REPO_URL})"] + ([f"[API]({API_URL}/docs)"] if API_URL else [])
st.markdown(" · ".join(links) + f" · data version `{metrics['data_sha256']}` · updated every Monday")
