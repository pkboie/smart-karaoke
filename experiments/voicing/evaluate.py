"""選門檻（validation）、歌手 bootstrap CI、permutation importance、存 out-of-fold 機率。

用法：python experiments/voicing/evaluate.py data/voicing/feats_all.npz {full|causal}
  full   ：全部特徵（含 rms_rel_db，需要整段最大音量 → 只適合離線）
  causal ：不用 rms_rel_db（即時可用）
輸出：data/voicing/oof_<tag>.npz；experiments/results/voicing/ 的 thr_results_、thr_summary_、thresholds_、importance_<tag>.csv
"""
import sys
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]
DATA = ROOT / "data" / "voicing"          # 中間產物（npz，不進 git）
OUT = ROOT / "experiments" / "results" / "voicing"

from compare_training import add_context, CTX  # noqa: E402

SNR_ORDER = [-99, 20, 10, 5, 0]
SNR_NAME = {-99: "clean", 20: "20", 10: "10", 5: "5", 0: "0"}


def bal_acc(y, pred):
    rec = pred[y == 1].mean()
    fa = pred[y == 0].mean()
    return (rec + 1 - fa) / 2, rec, fa


def best_threshold(y, score, grid):
    """回傳讓 balanced accuracy 最高的門檻（score >= thr → 有聲）。"""
    pos, neg = score[y == 1], score[y == 0]
    best = max(grid, key=lambda t: (np.mean(pos >= t) + np.mean(neg < t)) / 2)
    return float(best)


def main():
    d = np.load(sys.argv[1])
    X0, y, snr, singer, clip, frame = d["X"], d["y"], d["snr"], d["singer"], d["clip"], d["frame"]
    feats = list(d["feats"])
    fi = {f: i for i, f in enumerate(feats)}
    tag = sys.argv[2] if len(sys.argv) > 2 else "full"
    Xm = X0.copy()
    if tag == "causal":
        # 即時拿不到整段最大音量 → 模型不能用 rms_rel_db（設成常數 = 模型忽略）
        Xm[:, fi["rms_rel_db"]] = 0
    X = add_context(Xm, clip, snr)
    nf = len(feats)

    models = {
        "GradBoost": lambda: HistGradientBoostingClassifier(max_iter=300, learning_rate=0.1, random_state=0),
        "LogReg": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=300)),
    }
    # 方法 → 每一列的分數與二元判斷（out-of-fold）
    score = {k: np.full(len(y), np.nan, np.float32) for k in
             ["GradBoost", "LogReg", "Rule: frontend fixed", "Rule: clarity tuned", "Rule: YIN fixed", "Rule: RMS tuned"]}
    pred = {k: np.zeros(len(y), np.int8) for k in score}
    thr_log, imp_rows = [], []
    rng = np.random.default_rng(0)
    clarity, rms_rel = X0[:, fi["clarity"]], X0[:, fi["rms_rel_db"]]
    rms_lin = 10 ** (X0[:, fi["rms_db"]] / 20)

    for fold, (tr, te) in enumerate(GroupKFold(n_splits=5).split(X, y, singer)):
        t0 = time.time()
        gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=fold)
        itr, iva = next(gss.split(tr, y[tr], singer[tr]))
        itr, iva = tr[itr], tr[iva]
        val_singers = sorted(set(singer[iva]))

        # 固定規則（原本的系統）
        pred["Rule: frontend fixed"][te] = (clarity[te] >= 0.85) & (rms_lin[te] >= 0.01)
        score["Rule: frontend fixed"][te] = clarity[te]
        pred["Rule: YIN fixed"][te] = rms_rel[te] > 20 * np.log10(0.02)
        score["Rule: YIN fixed"][te] = rms_rel[te]
        # 在 validation 上調門檻的規則（公平對照）
        tc = best_threshold(y[iva], clarity[iva], np.round(np.arange(0.30, 1.00, 0.01), 2))
        tr_db = best_threshold(y[iva], rms_rel[iva], np.arange(-60, 0, 0.5))
        pred["Rule: clarity tuned"][te] = clarity[te] >= tc
        score["Rule: clarity tuned"][te] = clarity[te]
        pred["Rule: RMS tuned"][te] = rms_rel[te] >= tr_db
        score["Rule: RMS tuned"][te] = rms_rel[te]
        thr_log += [{"fold": fold, "method": "Rule: clarity tuned", "thr": tc, "val_singers": val_singers},
                    {"fold": fold, "method": "Rule: RMS tuned", "thr": tr_db, "val_singers": val_singers}]

        for mname, make in models.items():
            m = make().fit(X[itr], y[itr])            # 全部 SNR（noise-aug）
            pv = m.predict_proba(X[iva])[:, 1]
            thr = best_threshold(y[iva], pv, np.round(np.arange(0.05, 0.96, 0.01), 2))
            p = m.predict_proba(X[te])[:, 1]
            score[mname][te] = p
            pred[mname][te] = p >= thr
            thr_log.append({"fold": fold, "method": mname, "thr": thr, "val_singers": val_singers})

            if mname == "GradBoost":
                # permutation importance：同一個特徵的本格 + 前後 4 格一起打亂，看 AUC 掉多少
                for s in [-99, 10]:
                    idx = te[snr[te] == s]
                    idx = rng.choice(idx, min(60_000, len(idx)), replace=False)
                    Xs, ys = X[idx].copy(), y[idx]
                    base = roc_auc_score(ys, m.predict_proba(Xs)[:, 1])
                    for f in feats:
                        cols = [fi[f] + nf * j for j in range(len(CTX) + 1)]
                        drops = []
                        for rep in range(3):
                            Xp = Xs.copy()
                            perm = rng.permutation(len(Xs))
                            Xp[:, cols] = Xs[perm][:, cols]
                            drops.append(base - roc_auc_score(ys, m.predict_proba(Xp)[:, 1]))
                        imp_rows.append({"fold": fold, "snr": SNR_NAME[s], "feature": f,
                                         "auc_drop": float(np.mean(drops)), "base_auc": base})
        print(f"fold {fold} done {time.time() - t0:.0f}s  thr: " +
              ", ".join(f"{r['method']}={r['thr']}" for r in thr_log if r["fold"] == fold), flush=True)

    # 每位歌手 × SNR 的指標 → 重抽歌手 bootstrap
    rows = []
    for k in score:
        for s in SNR_ORDER:
            for sg in np.unique(singer):
                msk = (snr == s) & (singer == sg)
                b, rec, fa = bal_acc(y[msk], pred[k][msk])
                rows.append({"method": k, "snr": SNR_NAME[s], "singer": sg, "bal_acc": b,
                             "recall": rec, "false_alarm": fa, "n": int(msk.sum())})
    per = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    per.to_csv(OUT / f"thr_results_{tag}.csv", index=False)
    summ = []
    singers = np.unique(singer)
    for (k, s), g in per.groupby(["method", "snr"]):
        g = g.set_index("singer").loc[singers]
        boots = [g.loc[rng.choice(singers, len(singers))][["bal_acc", "recall", "false_alarm"]].mean()
                 for _ in range(2000)]
        boots = pd.DataFrame(boots)
        row = {"method": k, "snr": s}
        for c in ["bal_acc", "recall", "false_alarm"]:
            row[c] = g[c].mean()
            row[c + "_lo"], row[c + "_hi"] = boots[c].quantile([0.025, 0.975])
        msk = snr == [kk for kk, v in SNR_NAME.items() if v == s][0]
        row["auc"] = roc_auc_score(y[msk], score[k][msk])
        summ.append(row)
    summ = pd.DataFrame(summ)
    summ.to_csv(OUT / f"thr_summary_{tag}.csv", index=False)
    pd.DataFrame(thr_log).to_csv(OUT / f"thresholds_{tag}.csv", index=False)
    imp = pd.DataFrame(imp_rows)
    imp.to_csv(OUT / f"importance_{tag}.csv", index=False)
    np.savez_compressed(DATA / f"oof_{tag}.npz", clip=clip, snr=snr, frame=frame, y=y, singer=singer,
                        **{"pred_" + k: v for k, v in pred.items()},
                        **{"score_" + k: v for k, v in score.items()})

    order = ["clean", "20", "10", "5", "0"]
    tab = summ.assign(cell=summ.apply(lambda r: f"{r.bal_acc:.3f} [{r.bal_acc_lo:.2f},{r.bal_acc_hi:.2f}]", axis=1))
    print("\n== balanced accuracy, 歌手平均 [95% CI，重抽歌手] ==")
    print(tab.pivot(index="method", columns="snr", values="cell")[order].to_string())
    for c in ["recall", "false_alarm"]:
        print(f"\n== {c} ==")
        print(summ.pivot(index="method", columns="snr", values=c)[order].round(3).to_string())
    print("\n== thresholds ==")
    print(pd.DataFrame(thr_log).groupby("method")["thr"].agg(["mean", "min", "max"]).round(3).to_string())
    print("\n== permutation importance (AUC drop, mean of 5 folds) ==")
    print(imp.groupby(["feature", "snr"])["auc_drop"].mean().unstack("snr")[["clean", "10"]]
          .sort_values("10", ascending=False).round(4).to_string())


if __name__ == "__main__":
    main()
