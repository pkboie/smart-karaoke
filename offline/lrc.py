"""lrc 歌詞檔解析（任意歌曲匯入，#6）。

lrc 格式：每行 `[mm:ss.xx]歌詞`。
  - 一行可以有多個時間標籤（副歌重複）：`[00:18.00][01:30.00]我愛你有幾分` → 展開成兩行
  - `[ti:歌名]`、`[ar:歌手]`、`[offset:500]` 這類是資訊標籤，不是時間
  - `[offset:+N]`：依 lrc 慣例，正值 = 歌詞提早 N 毫秒 → 每個時間減 N/1000 秒
  - 只有時間、沒有文字的行（`[00:35.58]`）代表上一句唱完了 → 當作上一句的結束時間
  - 作詞、作曲、專輯這類資訊行、只有括號的行（「（間奏）」）不是歌詞，略過
"""
from __future__ import annotations

import re

TIME_TAG = re.compile(r"\[(\d+):(\d{1,2}(?:\.\d{1,3})?)\]")
INFO_TAG = re.compile(r"^\[([a-zA-Z]+):(.*)\]\s*$")
# 出現這些詞的行一定是資訊行（歌詞裡幾乎不會出現）
INFO_WORDS = ("作詞", "作曲", "編曲", "詞曲", "監製", "混音", "專輯")
# 這些詞歌詞裡也可能出現（「我是一個歌手」「為你演唱」），後面緊接冒號才算資訊行
INFO_LABELS = re.compile(r"(製作|演唱|出品|發行|歌手)\s*[:：]")
# 「周杰伦 - 简单爱」：歌手 - 歌名 的標題行（前後有空白的連字號，歌詞裡幾乎不會出現）
TITLE_LINE = re.compile(r"^\S.*\s[-–—]\s.*\S$")
ONLY_BRACKETS = re.compile(r"^[（(【\[].*[）)】\]]$")
# 要唱的單位：一個中日韓字，或一串英文字母／數字（一個英文單字）
UNIT = re.compile(r"[㐀-鿿豈-﫿]|[A-Za-z0-9']+")


def _is_info_line(text: str) -> bool:
    if any(w in text for w in INFO_WORDS) or INFO_LABELS.search(text) or TITLE_LINE.match(text):
        return True
    # 「詞：慎芝」「Lyrics: ...」：冒號出現在前 4 個字內
    head = text[:5]
    return ":" in head or "：" in head


def parse_lrc(text: str) -> list[dict]:
    """解析 lrc → [{"start": 秒, "end": 秒或 None, "text": 歌詞}]，依 start 排序。

    end = 下一個時間標籤（包含空白行、資訊行的時間標籤）；最後一行 None。
    """
    offset = 0.0
    stamps: list[tuple[float, str]] = []      # 所有時間標籤（含空白行），用來算 end
    for raw in text.splitlines():
        raw = raw.strip()
        m = INFO_TAG.match(raw)
        if m and not TIME_TAG.match(raw):
            if m.group(1).lower() == "offset":
                try:
                    offset = float(m.group(2).strip()) / 1000.0
                except ValueError:
                    pass
            continue
        times = []
        pos = 0
        while (t := TIME_TAG.match(raw, pos)):
            times.append(int(t.group(1)) * 60 + float(t.group(2)))
            pos = t.end()
        if not times:
            continue
        lyric = raw[pos:].strip()
        for t in times:
            stamps.append((t, lyric))

    stamps.sort(key=lambda s: s[0])
    lines = []
    for i, (t, lyric) in enumerate(stamps):
        if not lyric or _is_info_line(lyric) or ONLY_BRACKETS.match(lyric):
            continue
        end = stamps[i + 1][0] - offset if i + 1 < len(stamps) else None
        lines.append({"start": t - offset, "end": end, "text": lyric})
    return lines


def sung_units(text: str) -> list[str]:
    """一行歌詞 → 要唱的單位：中文一字一單位、英文一個單字一單位；標點和空白去掉。"""
    return UNIT.findall(text)
