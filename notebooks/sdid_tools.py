"""Synthetic difference-in-differences helpers for analyses C and D.

A numpy port of the R `synthdid` package (Arkhangelsky, Athey, Hirshberg, Imbens & Wager, 2021,
"Synthetic Difference-in-Differences", AER). Same defaults as `synthdid::synthdid_estimate`:
Frank-Wolfe weights with the paper's regularisation, a first pass of 100 iterations, sparsify, then up to
10,000 iterations. `sc_estimate` and `did_estimate` follow the R package's definitions.

Why a port instead of `import synthdid`: the PyPI `synthdid` package (0.10.1) pins numpy 1.23 / pandas 1.5
and crashes on pandas >= 3 (groupby().apply drops the grouping column). The port was checked against that
package in a pandas-2.2 environment (see the C notebook); estimates agree.

Layout convention: Y is an (N x T) array, control units first (rows 0..N0-1), treated units last;
pre-treatment periods first (columns 0..T0-1).
"""
from __future__ import annotations

import numpy as np


def _fw_step(A, x, b, eta):
    Ax = A @ x
    half_grad = (Ax - b) @ A + eta * x
    i = int(np.argmin(half_grad))
    d_x = -x.copy()
    d_x[i] = 1 - x[i]
    if np.all(d_x == 0):
        return x
    d_err = A[:, i] - Ax
    step = -(half_grad @ d_x) / (np.sum(d_err ** 2) + eta * np.sum(d_x ** 2))
    return x + min(1.0, max(0.0, step)) * d_x


def _sc_weight_fw(Y, zeta, intercept=True, lam=None, min_decrease=1e-3, max_iter=1000):
    """Y is (N0 x (T0+1)); finds weights on the first T0 columns that reproduce the last column."""
    Y = np.asarray(Y, dtype=float)
    N0, T0 = Y.shape[0], Y.shape[1] - 1
    lam = np.full(T0, 1 / T0) if lam is None else lam.copy()
    if intercept:
        Y = Y - Y.mean(axis=0)
    A, b = Y[:, :T0], Y[:, T0]
    eta = N0 * zeta ** 2
    vals = []
    t = 0
    while t < max_iter and (t < 2 or vals[-2] - vals[-1] > min_decrease ** 2):
        t += 1
        lam = _fw_step(A, lam, b, eta)
        err = Y @ np.append(lam, -1)
        vals.append(zeta ** 2 * np.sum(lam ** 2) + np.sum(err ** 2) / N0)
    return lam


def _sparsify(v):
    v = np.where(v <= v.max() / 4, 0, v)
    return v / v.sum()


def _collapsed_form(Y, N0, T0):
    N, T = Y.shape
    top = np.column_stack([Y[:N0, :T0], Y[:N0, T0:].mean(axis=1)])
    bottom = np.append(Y[N0:, :T0].mean(axis=0), Y[N0:, T0:].mean())
    return np.vstack([top, bottom])


def synthdid_estimate(Y, N0, T0, method="sdid", max_iter_pre_sparsify=100, max_iter=10000):
    """Return dict(tau, omega, lambda_, intercept) for method in {'sdid', 'sc', 'did'}."""
    Y = np.asarray(Y, dtype=float)
    N, T = Y.shape
    N1, T1 = N - N0, T - T0
    noise = np.std(np.diff(Y[:N0, :T0], axis=1), ddof=1)
    Yc = _collapsed_form(Y, N0, T0)

    if method == "did":
        omega, lam = np.full(N0, 1 / N0), np.full(T0, 1 / T0)
    else:
        if method == "sdid":
            eta_omega, omega_intercept = (N1 * T1) ** 0.25, True
        else:  # sc
            eta_omega, omega_intercept = 1e-6, False
        zeta_omega, zeta_lambda = eta_omega * noise, 1e-6 * noise
        min_dec = 1e-5 * noise
        # unit weights omega: controls' pre-period paths reproduce the treated pre-period path
        Ao = Yc[:, :T0].T  # T0 x (N0+1)
        omega = _sc_weight_fw(Ao, zeta_omega, omega_intercept, None, min_dec, max_iter_pre_sparsify)
        omega = _sc_weight_fw(Ao, zeta_omega, omega_intercept, _sparsify(omega), min_dec, max_iter)
        if method == "sdid":
            Al = Yc[:N0, :]  # N0 x (T0+1)
            lam = _sc_weight_fw(Al, zeta_lambda, True, None, min_dec, max_iter_pre_sparsify)
            lam = _sc_weight_fw(Al, zeta_lambda, True, _sparsify(lam), min_dec, max_iter)
        else:
            lam = np.zeros(T0)

    w_unit = np.append(-omega, np.full(N1, 1 / N1))
    w_time = np.append(-lam, np.full(T1, 1 / T1))
    tau = float(w_unit @ Y @ w_time)
    # level shift that the SDID / DiD estimator allows between treated and synthetic control
    treated = Y[N0:].mean(axis=0)
    synth = omega @ Y[:N0]
    intercept = float(lam @ (treated[:T0] - synth[:T0])) if method != "sc" else 0.0
    return {"tau": tau, "omega": omega, "lambda_": lam, "intercept": intercept,
            "treated_path": treated, "synth_path": synth + intercept}


def placebo_se(Y, N0, T0, method="sdid", reps=500, seed=431):
    """Arkhangelsky et al. Algorithm 4 (placebo variance) for one treated unit: re-assign treatment to a
    random control unit, re-estimate on the controls only; SE = sd of placebo estimates."""
    rng = np.random.default_rng(seed)
    Y0 = np.asarray(Y, dtype=float)[:N0]
    N1 = Y.shape[0] - N0
    ests = []
    for _ in range(reps):
        idx = rng.permutation(N0)
        Yp = Y0[idx]
        ests.append(synthdid_estimate(Yp, N0 - N1, T0, method)["tau"])
    ests = np.array(ests)
    return float(np.sqrt((reps - 1) / reps) * np.std(ests, ddof=1)), ests
