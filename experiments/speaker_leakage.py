import numpy as np
from pathlib import Path
import soundfile as sf


def apply_delay(audio, sr, delay_ms):
    """
    將音訊延後指定的毫秒數，並保持原本長度。

    audio: 一維音訊陣列
    sr: 取樣率，例如 16000
    delay_ms: 延遲毫秒數，例如 50
    """

    if delay_ms < 0:
        raise ValueError("delay_ms must be non-negative")

    delay_samples = int(round(sr * delay_ms / 1000))

    delayed = np.zeros_like(audio)

    if delay_samples == 0:
        return audio.copy()

    if delay_samples >= len(audio):
        return delayed

    delayed[delay_samples:] = audio[:-delay_samples]

    return delayed

def apply_reverb(audio, sr):
    """
    透過多次延遲與衰減，模擬簡單的房間反射。

    audio: 一維音訊陣列
    sr: 取樣率
    """

    reverb = audio.astype(np.float64).copy()

    reflections = [
        (30, 0.4),
        (70, 0.2),
        (120, 0.1)
    ]

    for delay_ms, gain in reflections:
        reflected = apply_delay(audio, sr, delay_ms)
        reverb += gain * reflected

    # 避免輸出峰值超過原始音訊的峰值
    original_peak = np.max(np.abs(audio)) if len(audio) else 0.0
    output_peak = np.max(np.abs(reverb)) if len(reverb) else 0.0

    if output_peak > 0 and original_peak > 0:
        reverb *= original_peak / output_peak

    return reverb.astype(audio.dtype)
def mix_speaker_leakage(
    vocals,
    accompaniment,
    sr,
    snr_db=10,
    delay_ms=50,
    use_reverb=True
):
    """
    模擬喇叭播放的伴奏外漏進麥克風。

    vocals: 人聲音訊
    accompaniment: 伴奏音訊
    sr: 取樣率
    snr_db: 目標 SNR
    delay_ms: 伴奏延遲時間（毫秒）
    use_reverb: 是否加入房間反射
    """

    # 1. 確保兩段音訊長度一致
    n = min(len(vocals), len(accompaniment))

    vocals = np.asarray(vocals[:n], dtype=np.float64)
    accompaniment = np.asarray(
        accompaniment[:n], dtype=np.float64
    )

    # 2. 對伴奏加入傳播延遲
    leakage = apply_delay(
        accompaniment,
        sr,
        delay_ms
    )

    # 3. 選擇是否加入房間反射
    if use_reverb:
        leakage = apply_reverb(leakage, sr)

    # 4. 計算人聲與外漏伴奏的平均能量
    vocal_power = np.mean(vocals ** 2)
    leakage_power = np.mean(leakage ** 2)

    if leakage_power == 0:
        raise ValueError("Leakage audio has zero power")

    # 5. 根據指定 SNR 計算伴奏音量
    target_ratio = 10 ** (snr_db / 10)

    gain = np.sqrt(
        vocal_power / (leakage_power * target_ratio)
    )

    # 6. 將外漏伴奏加入人聲
    mixed = vocals + gain * leakage

    return mixed.astype(np.float32)

if __name__ == "__main__":

    # 1. 設定 MIR-1K 測試音訊
    input_path = Path(
        "data/datasets/mir1k/MIR-1K/"
        "Wavfile/abjones_1_01.wav"
    )

    output_dir = Path("data/experiments/speaker_leakage")
    output_dir.mkdir(parents=True, exist_ok=True)

    # 2. 讀取 MIR-1K stereo 音訊
    audio, sr = sf.read(input_path)

    # MIR-1K: 左聲道為伴奏，右聲道為人聲
    accompaniment = audio[:, 0]
    vocals = audio[:, 1]

    print("Sample rate:", sr)
    print("Duration:", round(len(vocals) / sr, 2), "seconds")

    # 3. 設定三種測試條件
    conditions = [
        ("baseline", 0, False),
        ("delay_only", 50, False),
        ("delay_reverb", 50, True)
    ]

    # 4. 分別產生測試音訊
    for name, delay_ms, use_reverb in conditions:

        mixed = mix_speaker_leakage(
            vocals,
            accompaniment,
            sr,
            snr_db=10,
            delay_ms=delay_ms,
            use_reverb=use_reverb
        )

        output_path = output_dir / f"{name}_10db.wav"

        sf.write(
            output_path,
            mixed,
            sr,
            subtype="FLOAT"
        )

        # 5. 確認實際 SNR
        leakage = mixed.astype(np.float64) - vocals

        vocal_power = np.mean(vocals ** 2)
        leakage_power = np.mean(leakage ** 2)

        measured_snr = 10 * np.log10(
            vocal_power / leakage_power
        )

        print(
            f"{name}: "
            f"SNR = {measured_snr:.2f} dB, "
            f"saved to {output_path}"
        )