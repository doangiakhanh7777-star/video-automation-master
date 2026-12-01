"""Kịch bản theo cảnh: AI xem 1 khung hình mỗi cảnh → viết MỖI CẢNH 1 CÂU ngắn, đúng thứ đang hiện, theo phong cách."""
import json
import random
import re
from dataclasses import dataclass
from pathlib import Path

import httpx

from .llm import (LLMConfig, LLMError, allowed_tags, chat, count_fillers, filler_slots, parse_json, voice_tags)
from .textsim import similarity, words
from .tts import TAG_RE, plain_text

STYLES_FILE = Path(__file__).with_name("script_styles.json")
BUDGET = 0.75  # câu ngắn hơn cảnh một chút: giọng bắt tai, không kể lể
DESCRIBE_BATCH = 10


@dataclass(frozen=True)
class Shot:
    duration: float  # giây hình dự kiến
    desc: str  # AI mô tả khung hình


def styles() -> list[dict]:
    return json.loads(STYLES_FILE.read_text(encoding="utf-8"))


def custom_styles(lines: list[str]) -> list[dict]:
    """Phong cách người dùng tự thêm, mỗi dòng 'Tên: mô tả'."""
    out = []
    for ln in lines:
        name, sep, guide = ln.partition(":")
        if sep and name.strip() and guide.strip():
            out.append({"name": name.strip(), "group": "Tự thêm", "guide": guide.strip()})
    return out


def word_budget(sec: float, wps: float) -> int:
    return max(3, round(sec * wps * BUDGET))


def clean_tags(text: str, log=None) -> str:
    ok = allowed_tags()
    bad = sorted({m.group(1).strip().lower() for m in TAG_RE.finditer(text)} - ok)
    if bad and log:
        log(f"Bỏ tag ngoài thư viện giọng: {', '.join(bad)}")
    return TAG_RE.sub(lambda m: m.group(0) if m.group(1).strip().lower() in ok else "", text).strip()


DESCRIBE_SYSTEM = """Bạn mô tả ảnh cho người viết lời video ngắn.
Với MỖI ảnh theo đúng thứ tự, viết 1 câu tiếng Việt tối đa 12 từ nêu vật / bộ phận / hành động chính đang thấy
(ví dụ: "cận cảnh đuôi xe màu đỏ", "tay mở nắp bình giữ nhiệt", "cô gái cười cầm ly nước").
Trả về JSON: {"scenes": ["mô tả ảnh 1", "mô tả ảnh 2", ...]} với đúng số mục bằng số ảnh."""


def describe_frames(cfg: LLMConfig, images: list[bytes], client: httpx.Client | None = None, log=None) -> list[str]:
    out: list[str] = []
    for i in range(0, len(images), DESCRIBE_BATCH):
        batch = images[i:i + DESCRIBE_BATCH]
        user, got = f"Có {len(batch)} ảnh.", None
        for attempt in range(2):
            data = parse_json(chat(cfg, DESCRIBE_SYSTEM, user, temperature=0.2, client=client, log=log, images=batch,
                                   json_mode=True))
            got = data.get("scenes")
            if isinstance(got, list) and len(got) == len(batch) and all(isinstance(x, str) and x.strip() for x in got):
                break
            user = f"Có {len(batch)} ảnh. Lần trước trả {len(got) if isinstance(got, list) else 0} mục — cần ĐÚNG {len(batch)}."
        else:
            raise LLMError(f"AI xem hình trả về sai số lượng mô tả (cần {len(batch)}, nhận {len(got or [])}).")
        out += [x.strip() for x in got]
    return out


SCRIPT_SYSTEM = """Bạn là biên kịch TikTok Việt Nam: viết lời thoại lầy, bắt trend, giữ chân người xem cho giọng đọc AI.
PHONG CÁCH: {name} — {guide}
Video có {n} cảnh. Viết ĐÚNG {n} câu, câu thứ i đọc trong lúc cảnh thứ i đang hiện:
- Câu i phải nói về đúng thứ đang thấy trong cảnh i (xem mô tả cảnh); KHÔNG nhắc chi tiết không có trong cảnh đó.
- Câu 1 là HOOK cực cuốn cho 2–3 giây đầu. {cta}
- Lồng tên / điểm hay của chủ đề vào các câu một cách tự nhiên, gắn với thứ đang hiện trên hình.
- Mỗi câu NGẮN, không vượt số từ tối đa của cảnh (không tính tag). Thu hút là chính, không cần chi tiết.
- Chỉ dùng thông tin được cung cấp; KHÔNG bịa giá, số liệu, công dụng.
- Có thể đặt tag cảm xúc ở đầu câu, CHỈ lấy trong thư viện (đúng dạng [tag]); có thể dùng câu mẫu đi kèm nếu hợp:
{lib}
- {fillers}
Trả về JSON: {{"hook_text": "chữ to trên màn hình, tối đa 7 từ", "lines": ["câu cảnh 1", "...", "câu cảnh {n}"]}}"""


def write_scene_script(cfg: LLMConfig, shots: list[Shot], info: dict, original: str, style: dict,
                       fillers: list[str], level: str, wps: float, avoid: list[str] = (),
                       client: httpx.Client | None = None, log=None, attempts: int = 2,
                       tags: bool = True) -> tuple[str, list[str]]:
    """→ (hook_text, lines) với len(lines) == len(shots). tags=False: không dùng tag cảm xúc."""
    n = len(shots)
    lib = ("\n".join(f"  {g}: " + "; ".join(f"[{t}] {ex}".strip() for t, ex in items)
                     for g, items in voice_tags().items()) if tags else "  (KHÔNG dùng tag nào)")
    pool = [f for f in fillers if f.strip()]
    k = len(filler_slots(n, level)) if pool else 0
    rule = (f"Chèn khoảng {k} từ đệm, CHỈ chọn trong: {', '.join(pool)}; đặt đầu câu, không ở 2 câu liền nhau."
            if k else "Không chèn từ đệm / từ thô tục.")
    cta = (info.get("cta") or "").strip()
    cta_rule = (f"Câu cuối BẮT BUỘC chứa NGUYÊN VĂN, đủ từng chữ lời kêu gọi sau (chỉ được thêm tag / từ đệm phía trước, "
                f"được dài hơn số từ tối đa): “{cta}”" if cta else
                "Câu cuối BẮT BUỘC là lời kêu gọi tương tác (follow / bình luận / bấm giỏ hàng) hợp phong cách.")
    system = SCRIPT_SYSTEM.format(name=style["name"], guide=style["guide"], n=n, lib=lib, fillers=rule, cta=cta_rule)
    facts = "\n".join(f"{label}: {info[key]}" for key, label in (("topic", "Chủ đề / sản phẩm"), ("facts", "Thông tin chính"))
                      if info.get(key))
    scenes = "\n".join(f"{i + 1}. ({s.duration:.1f}s, tối đa {word_budget(s.duration, wps)} từ) {s.desc}"
                       for i, s in enumerate(shots))
    user = (f"THÔNG TIN:\n{facts or '(không có)'}\n"
            + (f"Kịch bản gốc (lấy ý, KHÔNG cần giữ nguyên):\n{original}\n" if original.strip() else "")
            + f"\nCÁC CẢNH:\n{scenes}"
            + (("\n\nCác clip trước đã dùng những lời sau, KHÔNG lặp lại câu chữ:\n" + "\n---\n".join(avoid)) if avoid else ""))
    feedback = ""
    for _ in range(attempts):
        data = parse_json(chat(cfg, system, user + feedback, temperature=0.95, client=client, log=log, json_mode=True))
        lines = data.get("lines")
        if isinstance(lines, list) and len(lines) == n and all(isinstance(x, str) and plain_text(x).strip() for x in lines):
            hook = data.get("hook_text") if isinstance(data.get("hook_text"), str) else ""
            lines = [clean_tags(x, log) for x in lines]
            if cta and not has_cta(lines[-1], cta):  # lời kêu gọi người dùng tự nhập: bắt buộc có ở câu cuối
                lines[-1] = cta_line(lines[-1], cta)  # THAY câu cuối (không nối) → không nói 2 lần kêu gọi
                if log:
                    log(f"AI không chép đúng lời kêu gọi → câu cuối thay bằng nguyên văn: “{cta}”")
            return plain_text(hook).strip(), lines
        feedback = (f"\n\nLần trước trả {len(lines) if isinstance(lines, list) else 0} câu (có câu rỗng?) — "
                    f"cần ĐÚNG {n} câu, mỗi câu có chữ.")
    raise LLMError(f"AI viết lời theo cảnh trả sai số câu (cần {n}) sau {attempts} lần.")


def has_cta(line: str, cta: str) -> bool:
    want = set(words(cta))
    return not want or len(want & set(words(plain_text(line)))) >= 0.8 * len(want)


def cta_line(line: str, cta: str) -> str:
    """Câu cuối = tag cảm xúc đầu câu AI đã đặt (nếu có) + lời kêu gọi nguyên văn."""
    lead = re.match(r"(?:\s*\[[^\]]*\])*", line).group().strip()
    end = "" if cta[-1] in ".!?…" else "!"
    return f"{lead} {cta}{end}".strip()


def script_similarity(lines: list[str], others: list[list[str]]) -> float:
    text = " ".join(plain_text(x) for x in lines)
    return max((similarity(text, " ".join(plain_text(x) for x in o)) for o in others), default=0.0)


SHORTEN_SYSTEM = """Rút gọn từng câu lời thoại video xuống TỐI ĐA số từ cho phép (không tính tag [..]).
Giữ ý chính và giọng lầy, giữ tag [..] ở đầu câu nếu có, GIỮ NGUYÊN lời kêu gọi (giỏ hàng, follow…) nếu câu có.
Trả về JSON: {"lines": ["...", ...]} đúng số câu, đúng thứ tự."""


def shorten_lines(cfg: LLMConfig, lines: list[str], limits: list[int], client: httpx.Client | None = None,
                  log=None) -> list[str]:
    user = "\n".join(f"{i + 1}. (tối đa {lim} từ) {ln}" for i, (ln, lim) in enumerate(zip(lines, limits, strict=True)))
    data = parse_json(chat(cfg, SHORTEN_SYSTEM, user, temperature=0.4, client=client, log=log, json_mode=True))
    out = data.get("lines")
    if not (isinstance(out, list) and len(out) == len(lines) and all(isinstance(x, str) and x.strip() for x in out)):
        raise LLMError(f"AI rút gọn câu trả sai số câu (cần {len(lines)}).")
    return [clean_tags(x, log) for x in out]


def insert_fillers_lines(lines: list[str], fillers: list[str], level: str, rng: random.Random) -> tuple[list[str], int]:
    """Dự phòng khi AI không chèn từ đệm: thêm vào đầu câu (sau tag), bỏ câu hook, không lặp từ liền nhau."""
    pool = [f.strip() for f in fillers if f.strip()]
    if not pool or count_fillers(" ".join(lines), pool):
        return lines, 0
    out, prev, slots = list(lines), None, filler_slots(len(lines), level)
    for i in slots:
        f = rng.choice([x for x in pool if x != prev] or pool)
        tags, rest = re.match(r"^((?:\[[^\]]*\]\s*)*)(.*)$", out[i], re.S).groups()
        out[i] = f"{tags}{f[0].upper()}{f[1:]}, {rest[:1].lower()}{rest[1:]}"
        prev = f
    return out, len(slots)


def line_words(line: str) -> int:
    return len(words(plain_text(line)))
