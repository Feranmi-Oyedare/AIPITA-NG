"""Forecasting models. Every model has the same two methods:
    fit(history)              learn from published quarters only
    predict(states, target)   forecast reported deaths for one target quarter
The backtest and the live forecast call every model the same way."""
from abc import ABC, abstractmethod

import numpy as np
import pandas as pd

import warnings

import statsmodels.api as sm


class Model(ABC):
    name = "base"
    min_quarters = 1

    def fit(self, history: pd.DataFrame) -> "Model":
        """history: one row per (state, period) with columns state, period, qtr, killed."""
        h = history.sort_values(["state", "period"])
        self.by_state = {st: g for st, g in h.groupby("state")}
        return self

    @abstractmethod
    def predict(self, states: list[str], target: str) -> pd.Series:
        """Forecast for each state in `target` (e.g. '2025Q1'); NaN where a state has no history."""

    def _same_quarter(self, state: str, target: str) -> pd.Series:
        """This state's past values for the same quarter of the year as the target."""
        h = self.by_state.get(state)
        if h is None:
            return pd.Series(dtype=float)
        return h.loc[h["qtr"] == int(target[-1]), "killed"]


class Tier2(Model):
    """Paper Tier 2: negative binomial regression with a state effect, a quarter-of-year effect and a
    COVID-2020Q2 flag; recent quarters weigh more (half-life 2 years)."""
    name = "Tier 2"
    min_quarters = 3

    def __init__(self, half_life_years: float = 2.0):
        self.half_life_years = half_life_years

    def _design(self, states, qtrs, periods) -> np.ndarray:
        s = pd.get_dummies(pd.Categorical(list(states), categories=self.states), prefix="s", drop_first=True, dtype=float)
        q = pd.get_dummies(pd.Categorical(list(qtrs), categories=[1, 2, 3, 4]), prefix="q", drop_first=True, dtype=float)
        X = pd.concat([s, q], axis=1)
        X["covid"] = (pd.Series(list(periods)) == "2020Q2").astype(float).values
        return sm.add_constant(X, has_constant="add").to_numpy()

    def fit(self, history):
        super().fit(history)
        self.states = sorted(history["state"].unique())
        y = history["killed"].to_numpy(dtype=float)
        X = self._design(history["state"], history["qtr"], history["period"])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:   # step 1: estimate over-dispersion (alpha)
                a = sm.NegativeBinomial(y, X).fit(disp=0, maxiter=300, method="bfgs").params[-1]
                a = float(np.clip(a, 0.01, 2)) if np.isfinite(a) else 0.2
            except Exception:
                a = 0.2
            age = pd.PeriodIndex(history["period"], freq="Q").asi8
            w = 0.5 ** ((age.max() - age) / 4 / self.half_life_years)
            # step 2: weighted negative binomial regression with that alpha
            self.params = sm.GLM(y, X, family=sm.families.NegativeBinomial(alpha=a), var_weights=w).fit().params
        self.alpha = a
        return self

    def predict(self, states, target):
        states = list(states)
        X = self._design(states, [int(target[-1])] * len(states), [target] * len(states))
        mu = pd.Series(np.exp(X @ self.params), index=states, name=self.name)
        mu[[s not in self.states for s in states]] = np.nan     # never guess for an unseen state
        return mu


class SeasonalNaive(Model):
    """Same quarter last year (or the most recent published one)."""
    name = "Seasonal naive"

    def predict(self, states, target):
        out = {}
        for st in states:
            same = self._same_quarter(st, target)
            out[st] = same.iloc[-1] if len(same) else np.nan
        return pd.Series(out, name=self.name)


def seasonal_index(history: pd.DataFrame) -> pd.Series:
    """How much each quarter of the year differs from normal, averaged over states.
    Scaled to average 1, so 1.2 means that quarter is usually 20% above a state's mean."""
    ratio = history["killed"] / history.groupby("state")["killed"].transform("mean")
    idx = ratio.groupby(history["qtr"]).mean()
    return idx / idx.mean()


class Tier1(Model):
    """Paper Tier 1: the state's recent level with the season removed, times the target quarter's factor."""

    def __init__(self, window: int | None = 8):
        self.window = window                                    # None = use all quarters
        self.name = "Tier 1 (last 8 quarters)" if window == 8 else "Tier 1"

    def fit(self, history):
        super().fit(history)
        self.index = seasonal_index(history)
        return self

    def predict(self, states, target):
        q = int(target[-1])
        out = {}
        for st in states:
            h = self.by_state.get(st)
            if h is None:
                out[st] = np.nan
                continue
            level = h["killed"] / h["qtr"].map(self.index)        # remove the season
            if self.window:
                level = level.tail(self.window)
            out[st] = level.mean() * self.index.get(q, 1.0)       # put the target season back
        return pd.Series(out, name=self.name)


class Persistence(Model):
    """The state's most recent published value, whatever quarter it was."""
    name = "Persistence"

    def predict(self, states, target):
        out = {}
        for st in states:
            h = self.by_state.get(st)
            out[st] = h["killed"].iloc[-1] if h is not None else np.nan
        return pd.Series(out, name=self.name)


class SeasonalAverage(Model):
    """Average of the last 3 published values for the same quarter of the year."""
    name = "Seasonal average (3 yrs)"

    def predict(self, states, target):
        out = {}
        for st in states:
            same = self._same_quarter(st, target)
            out[st] = same.tail(3).mean() if len(same) else np.nan
        return pd.Series(out, name=self.name)