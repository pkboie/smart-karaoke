"""Voicing detector：規則 vs. 學習模型，依歌手 GroupKFold。

用法：python experiments/voicing/compare_training.py data/voicing/feats_all.npz \
        experiments/results/voicing/compare_training.csv

比較「只用乾淨人聲訓練」vs.「訓練時混入伴奏」，三種模型，門檻固定 0.5。
"""
import sys
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

CTX = [-2, -1, 1, 2]   # 前後各 2 格（±40 ms）


def add_context(X, clip, snr):
    """同一段、同一 SNR 內的前後格特徵；邊界用自己補。"""
    key = pd.Series(clip).astype(str) + "|" + pd.Series(snr).astype(str)
    starts = np.r_[0, np.flatnonzero(key.values[1:] != key.values[:-1]) + 1, len(X)]
    parts = [X]
    for k in CTX:
        sh = np.empty_like(X)
        for a, b in zip(starts[:-1], starts[1:]):
            idx = np.clip(np.arange(a, b) + k, a, b - 1)
            sh[a:b] = X[idx]
        parts.append(sh)
    return np.hstack(parts)


def metrics(y, pred, score=None):
    tp = np.sum((pred == 1) & (y == 1)); fn = np.sum((pred == 0) & (y == 1))
    fp = np.sum((pred == 1) & (y == 0)); tn = np.sum((pred == 0) & (y == 0))
    rec = tp / (tp + fn); fa = fp / (fp + tn)
    prec = tp / max(tp + fp, 1)
    return {"auc": roc_auc_score(y, score) if score is not None else np.nan,
            "recall": rec, "false_alarm": fa, "bal_acc": (rec + 1 - fa) / 2,
            "f1": 2 * prec * rec / max(prec + rec, 1e-9)}


def main():
    d = np.load(sys.argv[1])
    X0, y, snr, singer, clip = d["X"], d["y"], d["snr"], d["singer"], d["clip"]
    feats = list(d["feats"])
    t0 = time.time()
    X = add_context(X0, clip, snr)
    print(f"context features {X.shape} in {time.time() - t0:.1f}s", flush=True)
    fi = {f: i for i, f in enumerate(feats)}

    models = {
        "LogReg": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=300)),
        "GradBoost": lambda: HistGradientBoostingClassifier(max_iter=300, learning_rate=0.1, random_state=0),
        "MLP": lambda: make_pipeline(StandardScaler(), MLPClassifier((64, 32), max_iter=30, early_stopping=True,
                                                                     random_state=0)),
    }
    rows = []
    gkf = GroupKFold(n_splits=5)
    rng = np.random.default_rng(0)
    for fold, (tr, te) in enumerate(gkf.split(X, y, singer)):
        print(f"fold {fold}: test singers {sorted(set(singer[te]))}", flush=True)
        # 兩種訓練資料：只有乾淨人聲 vs. 全部 SNR（augmentation）
        train_sets = {"clean-only": tr[snr[tr] == -99], "noise-aug": tr}
        preds = {}
        # 規則（不用訓練）
        rms_lin = 10 ** (X0[te, fi["rms_db"]] / 20)
        preds[("Rule: frontend clarity>=0.85 & rms>=0.01", "-")] = (
            ((X0[te, fi["clarity"]] >= 0.85) & (rms_lin >= 0.01)).astype(int), X0[te, fi["clarity"]])
        preds[("Rule: YIN rms>2% of max", "-")] = (
            (X0[te, fi["rms_rel_db"]] > 20 * np.log10(0.02)).astype(int), X0[te, fi["rms_rel_db"]])
        for tname, idx in train_sets.items():
            for mname, make in models.items():
                t1 = time.time()
                sub = idx if mname != "MLP" else rng.choice(idx, min(400_000, len(idx)), replace=False)
                m = make().fit(X[sub], y[sub])
                p = m.predict_proba(X[te])[:, 1]
                preds[(mname, tname)] = ((p >= 0.5).astype(int), p)
                print(f"  {mname:9s} {tname:10s} {time.time() - t1:6.1f}s", flush=True)
        for (mname, tname), (pred, score) in preds.items():
            for s in np.unique(snr[te]):
                m = snr[te] == s
                rows.append({"fold": fold, "method": mname, "train": tname,
                             "snr": "clean" if s == -99 else int(s),
                             **metrics(y[te][m], pred[m], score[m])})
    res = pd.DataFrame(rows)
    res.to_csv(sys.argv[2], index=False)
    order = ["clean", 20, 10, 5, 0]
    for metric in ["auc", "bal_acc", "recall", "false_alarm"]:
        t = res.groupby(["method", "train", "snr"])[metric].mean().unstack("snr")[order]
        print(f"\n== {metric} (mean of 5 singer-grouped folds) ==")
        print(t.round(3).to_string())
    print(f"\ntotal {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
