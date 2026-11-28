"""Listening-data statistics (roadmap item 3).

Two models, both fed by the same tidy rows:

* **Bradley–Terry** — each listener's pairwise preference (higher overall score
  wins; ties dropped) is fitted by maximum likelihood.  Strengths, standard
  errors and bootstrap rank probabilities answer "which chain is preferred,
  and how sure are we?".
* **Multi-factor ANOVA** — sequential (Type I) sums of squares for candidate,
  condition and their interaction, with F tests, p values and partial eta².
  Balanced designs make Type I equal to the usual balanced ANOVA; unbalanced
  designs are explicitly labelled Type I.

Input accepts either the project's panel shape or tidy rows::

    {"candidates": {"a": {"scores": {"L1": {"timbre_naturalness": 4, ...}}}},
     "factors": {"L1": {"condition": "headphones", "experience": "pro"}}}

    {"rows": [{"candidate": "a", "listener": "L1", "dimension": "timbre_naturalness",
               "score": 4, "condition": "headphones"}]}
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy import optimize, stats

from .perceive import DIMENSIONS


# ---------------------------------------------------------------------- dataset
@dataclass
class TidyData:
    rows: List[Dict[str, object]]
    candidates: List[str]
    listeners: List[str]
    factors: List[str] = field(default_factory=list)

    def overall(self) -> List[Dict[str, object]]:
        """Collapse dimensions to one overall score per candidate/listener."""
        core = ("candidate", "listener", "dimension", "score")
        factor_keys = sorted({k for row in self.rows for k in row if k not in core})
        grouped: Dict[tuple, List[float]] = {}
        meta: Dict[tuple, Dict[str, object]] = {}
        for row in self.rows:
            extra = {k: row[k] for k in factor_keys if k in row}
            key = (str(row["candidate"]), str(row["listener"]),
                   tuple(str(extra.get(k, "—")) for k in factor_keys))
            grouped.setdefault(key, []).append(float(row["score"]))
            meta.setdefault(key, extra)
        out = []
        for key, scores in grouped.items():
            cid, listener = key[0], key[1]
            rec = {"candidate": cid, "listener": listener,
                   "score": float(np.mean(scores)), "dimensions": len(scores)}
            rec.update(meta[key])
            out.append(rec)
        return out

    def to_dict(self) -> Dict[str, object]:
        return {"rows": self.rows, "candidates": self.candidates,
                "listeners": self.listeners, "factors": self.factors}


def load_data(path: str | Path) -> TidyData:
    return parse_data(json.loads(Path(path).read_text(encoding="utf-8")))


def parse_data(data: Dict[str, object]) -> TidyData:
    rows: List[Dict[str, object]] = []
    if "rows" in data:
        for row in data["rows"]:  # type: ignore[index]
            row = dict(row)
            for key in ("candidate", "listener", "dimension", "score"):
                if key not in row:
                    raise ValueError(f"row missing {key!r}: {row}")
            rows.append(row)
    elif "candidates" in data:
        factors = dict(data.get("factors") or {})
        for cid, obj in data["candidates"].items():  # type: ignore[union-attr]
            scores = obj.get("scores") or {}
            if not scores:
                raise ValueError(f"candidate {cid} has no scores")
            for listener, dims in scores.items():
                for dim, score in dims.items():
                    row = {"candidate": str(cid), "listener": str(listener),
                           "dimension": str(dim), "score": float(score)}
                    row.update(factors.get(listener, {}))
                    rows.append(row)
    else:
        raise ValueError("data needs `candidates` or `rows`")
    if not rows:
        raise ValueError("empty listening dataset")
    candidates = sorted({str(r["candidate"]) for r in rows})
    listeners = sorted({str(r["listener"]) for r in rows})
    base = {"candidate", "listener", "dimension", "score"}
    factors = sorted({k for r in rows for k in r if k not in base})
    return TidyData(rows=rows, candidates=candidates, listeners=listeners, factors=factors)


# ---------------------------------------------------------------- Bradley–Terry
def preference_matrix(overall: Sequence[Dict[str, object]], candidates: Sequence[str]) -> np.ndarray:
    """Count pairwise listener wins (ties ignored)."""
    idx = {c: i for i, c in enumerate(candidates)}
    wins = np.zeros((len(candidates), len(candidates)))
    by_listener: Dict[str, List[Dict[str, object]]] = {}
    for rec in overall:
        by_listener.setdefault(str(rec["listener"]), []).append(rec)
    for recs in by_listener.values():
        acc: Dict[str, List[float]] = {}
        for r in recs:
            acc.setdefault(str(r["candidate"]), []).append(float(r["score"]))
        vals = {c: float(np.mean(v)) for c, v in acc.items()}
        for a in candidates:
            if a not in vals:
                continue
            for b in candidates:
                if b <= a or b not in vals:
                    continue
                if vals[a] > vals[b]:
                    wins[idx[a], idx[b]] += 1
                elif vals[b] > vals[a]:
                    wins[idx[b], idx[a]] += 1
    return wins


def fit_bradley_terry(wins: np.ndarray) -> Dict[str, object]:
    """MM (Zermelo) fit for Bradley–Terry strengths.

    The MM update ``s_i <- w_i / sum_j n_ij/(s_i+s_j)`` is monotone and does
    not diverge on complete dominance, where a gradient optimiser would run to
    infinity.  Strengths are normalised to mean 1; standard errors come from a
    numerical Hessian of the negative log-likelihood in log-strength space.
    """
    n = wins.shape[0]
    if n == 1:
        return {"strengths": [1.0], "se": [0.0], "log_likelihood": 0.0, "iterations": 0}
    if n == 2:
        a, b = float(wins[0, 1]), float(wins[1, 0])
        if a + b == 0:
            return {"strengths": [1.0, 1.0], "se": [0.0, 0.0],
                    "log_likelihood": 0.0, "iterations": 0, "warning": "no non-tied pairs"}
        ratio = (a + 0.5) / (b + 0.5)
        root = math.sqrt(ratio)
        norm = root + 1.0 / root
        se_logit = math.sqrt(1.0 / (a + 0.5) + 1.0 / (b + 0.5))
        return {"strengths": [2 * root / norm, 2 / root / norm],
                "se": [se_logit / 2 * (2 * root / norm), se_logit / 2 * (2 / root / norm)],
                "log_likelihood": float(a * math.log(ratio / (1 + ratio))
                                        + b * math.log(1 / (1 + ratio))),
                "iterations": 0}

    games = wins + wins.T
    total_games = float(games.sum())
    if total_games == 0:
        return {"strengths": [1.0] * n, "se": [0.0] * n,
                "log_likelihood": 0.0, "iterations": 0, "warning": "no non-tied pairs"}

    # Half-win smoothing keeps the MLE finite when one chain dominates every
    # listener (raw wins alone would drive the strength to zero).
    wins_fit = np.where(games > 0, wins + 0.5, 0.0)
    s = np.ones(n)
    w = wins_fit.sum(axis=1)
    for it in range(1, 201):
        denom = np.array([sum((wins_fit[i, j] + wins_fit[j, i]) / (s[i] + s[j]) for j in range(n) if i != j)
                          for i in range(n)])
        new = np.where(w > 0, w / np.maximum(denom, 1e-12), 1e-9)
        new = np.maximum(new, 1e-9)
        new = new / new.mean()
        if np.max(np.abs(np.log(new) - np.log(s))) < 1e-9:
            s = new
            break
        s = new
    theta = np.log(s)
    theta -= theta.mean()

    def nll_full(full: np.ndarray) -> float:
        logp = full[:, None] - np.logaddexp(full[:, None], full[None, :])
        return -float(np.sum(wins_fit * logp))

    def nll(logs: np.ndarray) -> float:
        return nll_full(np.concatenate([logs, [-float(np.sum(logs))]]))

    p = n - 1
    h = 1e-3
    hess = np.zeros((p, p))
    base = theta[:-1]
    e = np.eye(p)
    for i in range(p):
        for j in range(p):
            hess[i, j] = (nll(base + e[i] * h + e[j] * h) - nll(base + e[i] * h - e[j] * h)
                          - nll(base - e[i] * h + e[j] * h) + nll(base - e[i] * h - e[j] * h)) / (4 * h * h)
    try:
        cov = np.linalg.pinv(hess)
        se_free = np.sqrt(np.clip(np.diag(cov), 0, 25.0))
        if not np.any(se_free > 0):
            se_free = np.full(p, 1.0 / math.sqrt(max(total_games, 1.0)))
        se = np.concatenate([se_free, [float(np.mean(se_free)) if len(se_free) else 0.0]])
    except Exception:
        se = np.full(n, 1.0 / math.sqrt(max(total_games, 1.0)))
    return {"strengths": [float(x) for x in s],
            "se": [float(x) for x in se],
            "log_likelihood": float(-nll_full(theta)), "iterations": it}


def _nll_from_free(free: np.ndarray, wins: np.ndarray) -> float:
    full = np.concatenate([free, [-float(np.sum(free))]])
    full = full - full.mean()
    logp = full[:, None] - np.logaddexp(full[:, None], full[None, :])
    return -float(np.sum(wins * logp))


def rank_probabilities(overall: Sequence[Dict[str, object]], candidates: Sequence[str],
                       trials: int = 500, seed: int = 11) -> Dict[str, float]:
    """Bootstrap over listeners: how often does each candidate finish first?"""
    listeners = sorted({str(r["listener"]) for r in overall})
    if len(candidates) <= 1 or len(listeners) < 2:
        return {c: (1.0 if i == 0 else 0.0) for i, c in enumerate(candidates)}
    rng = np.random.default_rng(seed)
    by_listener: Dict[str, List[Dict[str, object]]] = {}
    for rec in overall:
        by_listener.setdefault(str(rec["listener"]), []).append(rec)
    top = {c: 0 for c in candidates}
    for _ in range(trials):
        sample = [listeners[i] for i in rng.integers(0, len(listeners), len(listeners))]
        rows = [r for li in sample for r in by_listener[li]]
        wins = preference_matrix(rows, candidates)
        fit = fit_bradley_terry(wins)
        strengths = np.asarray(fit["strengths"], dtype=float)
        top[candidates[int(np.argmax(strengths))]] += 1
    return {c: round(top[c] / trials, 3) for c in candidates}


# ------------------------------------------------------------------------- ANOVA
def _dummies(values: Sequence[str], levels: Sequence[str]) -> np.ndarray:
    out = np.zeros((len(values), max(0, len(levels) - 1)))
    index = {v: i for i, v in enumerate(levels)}
    for row, v in enumerate(values):
        j = index[v]
        if j > 0:
            out[row, j - 1] = 1.0
    return out


def two_way_anova(overall: Sequence[Dict[str, object]], factor_a: str, factor_b: str) -> Dict[str, object]:
    """Sequential Type I ANOVA for A, B and A×B."""
    y = np.asarray([float(r["score"]) for r in overall])
    a = [str(r.get(factor_a, "—")) for r in overall]
    b = [str(r.get(factor_b, "—")) for r in overall]
    la, lb = sorted(set(a)), sorted(set(b))
    if len(la) < 2 or len(lb) < 2:
        return one_way_anova(overall, factor_a if len(la) >= 2 else factor_b)

    A = _dummies(a, la)
    B = _dummies(b, lb)
    X1 = np.column_stack([np.ones(len(y)), A])
    X2 = np.column_stack([X1, B])
    inter = np.column_stack([A[:, i] * B[:, j] for i in range(A.shape[1]) for j in range(B.shape[1])]) \
        if A.shape[1] and B.shape[1] else np.zeros((len(y), 0))
    X3 = np.column_stack([X2, inter]) if inter.shape[1] else X2

    def sse(X: np.ndarray) -> Tuple[float, int]:
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        resid = y - X @ beta
        return float(resid @ resid), int(np.linalg.matrix_rank(X))

    sse0, df0 = sse(np.ones((len(y), 1)))
    sse1, df1 = sse(X1)
    sse2, df2 = sse(X2)
    sse3, df3 = sse(X3)
    df_res = max(1, len(y) - df3)
    ms_res = sse3 / df_res
    terms = [
        {"term": factor_a, "ss": max(0.0, sse0 - sse1), "df": df1 - df0},
        {"term": factor_b, "ss": max(0.0, sse1 - sse2), "df": df2 - df1},
        {"term": f"{factor_a}:{factor_b}", "ss": max(0.0, sse2 - sse3), "df": df3 - df2},
    ]
    for t in terms:
        t["ms"] = t["ss"] / t["df"] if t["df"] else 0.0
        t["F"] = t["ms"] / ms_res if ms_res > 0 else 0.0
        t["p"] = float(stats.f.sf(t["F"], t["df"], df_res)) if t["df"] else 1.0
        t["partial_eta_sq"] = max(0.0, t["ss"] / (t["ss"] + sse3)) if (t["ss"] + sse3) > 0 else 0.0
    return {"design": "two-way Type I", "factors": [factor_a, factor_b],
            "levels": {factor_a: la, factor_b: lb}, "n": int(len(y)),
            "residual": {"ss": sse3, "df": df_res, "ms": ms_res},
            "terms": terms, "note": "Type I（序贯）平方和；平衡设计下与平衡 ANOVA 一致"}


def one_way_anova(overall: Sequence[Dict[str, object]], factor: str) -> Dict[str, object]:
    y = np.asarray([float(r["score"]) for r in overall])
    groups = [str(r.get(factor, "—")) for r in overall]
    levels = sorted(set(groups))
    if len(levels) < 2:
        return {"design": "one-way Type I", "factors": [factor], "levels": {factor: levels},
                "n": int(len(y)), "residual": {"ss": float(((y - y.mean()) ** 2).sum()),
                                               "df": max(1, len(y) - 1), "ms": 0.0},
                "terms": [], "note": "因子只有一个水平，无法检验"}
    X = np.column_stack([np.ones(len(y)), _dummies(groups, levels)])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    sse = float(resid @ resid)
    sst = float(((y - y.mean()) ** 2).sum())
    df_term = len(levels) - 1
    df_res = max(1, len(y) - len(levels))
    ms_res = sse / df_res
    ss_term = sst - sse
    F = (ss_term / df_term) / ms_res if ms_res > 0 else 0.0
    return {"design": "one-way Type I", "factors": [factor], "levels": {factor: levels},
            "n": int(len(y)), "residual": {"ss": sse, "df": df_res, "ms": ms_res},
            "terms": [{"term": factor, "ss": ss_term, "df": df_term,
                       "ms": ss_term / df_term, "F": F,
                       "p": float(stats.f.sf(F, df_term, df_res)),
                       "partial_eta_sq": ss_term / (ss_term + sse) if sst > 0 else 0.0}],
            "note": "Type I（序贯）平方和"}


# ------------------------------------------------------------------------ report
def analyze(data: Dict[str, object], bootstrap: int = 500) -> Dict[str, object]:
    tidy = parse_data(data)
    overall = tidy.overall()
    wins = preference_matrix(overall, tidy.candidates)
    bt = fit_bradley_terry(wins)
    strengths = dict(zip(tidy.candidates, bt["strengths"]))
    se = dict(zip(tidy.candidates, bt["se"]))
    ranks = rank_probabilities(overall, tidy.candidates, trials=bootstrap)

    desc = []
    for c in tidy.candidates:
        vals = [float(r["score"]) for r in overall if str(r["candidate"]) == c]
        arr = np.asarray(vals)
        ci = 1.96 * float(arr.std(ddof=1)) / math.sqrt(len(arr)) if len(arr) > 1 else 0.0
        desc.append({"candidate": c, "n": len(arr), "mean": round(float(arr.mean()), 2),
                     "ci95": round(ci, 2), "sd": round(float(arr.std(ddof=1)), 2) if len(arr) > 1 else 0.0,
                     "strength": round(strengths.get(c, 0.0), 3),
                     "strength_se": round(se.get(c, 0.0), 3),
                     "rank_probability": ranks.get(c, 0.0)})

    anova = None
    factors = tidy.factors
    if factors:
        a = "candidate"
        b = factors[0]
        if b == "listener" and "condition" in factors:
            b = "condition"
        anova = two_way_anova(overall, a, b)
    else:
        anova = one_way_anova(overall, "candidate")

    return {"n_listeners": len(tidy.listeners), "n_candidates": len(tidy.candidates),
            "n_rows": len(tidy.rows), "factors": factors,
            "wins": wins.tolist(), "candidates": tidy.candidates,
            "bradley_terry": {"log_likelihood": round(bt["log_likelihood"], 3),
                              "iterations": bt.get("iterations", 0), "warning": bt.get("warning")},
            "descriptives": desc, "anova": anova,
            "note": "偏好模型基于听评人两两比较（同分弃权）；ANOVA 为序贯 Type I。"}
