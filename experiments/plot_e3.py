from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt


# 1. 設定輸入與輸出路徑
RESULTS_DIR = Path("experiments/results")
INPUT_CSV = RESULTS_DIR / "e3_final_100.csv"

OUTPUT_DIR = RESULTS_DIR / "e3_figures"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# 2. 讀取實驗資料
df = pd.read_csv(INPUT_CSV)


# 3. 設定顯示順序
snr_order = ["clean", "20", "10", "5", "0", "-5"]

methods = ["yin", "pyin", "crepe", "pitchy"]

method_labels = {
    "yin": "YIN",
    "pyin": "pYIN",
    "crepe": "CREPE",
    "pitchy": "pitchy"
}


# 4. 將 SNR 轉換成字串，避免數字與 clean 混用
df["snr_db"] = df["snr_db"].astype(str)


# 5. 計算每種演算法、每個 SNR 的平均值
summary = (
    df.groupby(["method", "snr_db"], as_index=False)
    .mean(numeric_only=True)
)


# 6. 定義繪圖函式
def plot_metric(metric, title, ylabel, filename):

    plt.figure(figsize=(9, 5))

    for method in methods:

        method_data = summary[summary["method"] == method]

        values = []

        for snr in snr_order:

            row = method_data[method_data["snr_db"] == snr]

            value = row[metric].iloc[0]

            values.append(value * 100)

        plt.plot(
            snr_order,
            values,
            marker="o",
            linewidth=2,
            label=method_labels[method]
        )

    plt.title(title)
    plt.xlabel("Signal-to-Noise Ratio (dB)")
    plt.ylabel(ylabel)

    plt.ylim(0, 105)

    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()

    output_path = OUTPUT_DIR / filename

    plt.savefig(output_path, dpi=300)
    plt.close()

    print(f"Saved: {output_path}")


# 7. 產生三張圖
plot_metric(
    "rpa",
    "Noise Robustness: Raw Pitch Accuracy",
    "Raw Pitch Accuracy (%)",
    "e3_rpa.png"
)

plot_metric(
    "rca",
    "Noise Robustness: Raw Chroma Accuracy",
    "Raw Chroma Accuracy (%)",
    "e3_rca.png"
)

plot_metric(
    "voicing_recall",
    "Noise Robustness: Voicing Recall",
    "Voicing Recall (%)",
    "e3_voicing_recall.png"
)


print("E3 plots completed!")