"""Chuẩn hóa & đo độ tương đồng văn bản tiếng Việt (giữ dấu)."""
import re
import unicodedata
from difflib import SequenceMatcher


def words(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).lower()
    return re.findall(r"\w+", text)


def similarity(a: str, b: str) -> float:
    """Kết hợp thứ tự từ (SequenceMatcher) và trùng cụm 3 từ (Jaccard); lấy giá trị cao hơn để chặt chẽ."""
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return 0.0
    seq = SequenceMatcher(None, wa, wb, autojunk=False).ratio()
    ga = {tuple(wa[i:i + 3]) for i in range(max(1, len(wa) - 2))}
    gb = {tuple(wb[i:i + 3]) for i in range(max(1, len(wb) - 2))}
    jac = len(ga & gb) / len(ga | gb)
    return max(seq, jac)


def opening(text: str, n: int = 4) -> tuple[str, ...]:
    return tuple(words(text)[:n])
