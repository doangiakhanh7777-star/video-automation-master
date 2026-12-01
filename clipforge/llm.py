"""LLM (Gemini / OpenAI-compatible): nhấn nhá kịch bản và biến tấu kịch bản không trùng lặp."""
import base64
import json
import math
import random
import re
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path

import httpx

from .net import APIError, post, request
from .textsim import opening, similarity, words
from .tts import TAG_RE, plain_text

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMError(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMConfig:
    provider: str  # "gemini" | "openai"
    api_key: str
    model: str
    base_url: str = "https://api.openai.com/v1"
    fallback_model: str = ""  # trống = không dùng; chỉ chuyển sang khi model chính quá tải/hết quota


OVERLOAD_STATUS = {429, 500, 502, 503, 504}


# Model không sinh văn bản qua chat (giọng nói, ảnh, kiểm duyệt, realtime...) → không cho chọn.
SKIP_WORDS = ("image", "tts", "audio", "embedding", "imagen", "veo", "lyria", "banana", "live", "robotics", "aqa",
              "whisper", "transcribe", "realtime", "moderation", "dall-e", "sora", "search", "computer-use",
              "deep-research", "codex", "instruct", "davinci", "babbage")
OPENAI_CHAT_PREFIXES = ("gpt-", "o1", "o3", "o4", "chatgpt-")


def list_models(cfg: LLMConfig, client: httpx.Client | None = None) -> list[str]:
    """Model sinh văn bản mà key này được dùng (để chọn, tránh model đã ngừng cấp)."""
    if not cfg.api_key:
        raise LLMError("Chưa nhập API key LLM.")
    client = client or httpx.Client(timeout=30)
    try:
        if cfg.provider == "gemini":
            resp = request(client, "GET", "https://generativelanguage.googleapis.com/v1beta/models", service="Gemini",
                           headers={"x-goog-api-key": cfg.api_key}, params={"pageSize": 500})
            names = [m["name"].removeprefix("models/") for m in resp.json().get("models", [])
                     if "generateContent" in m.get("supportedGenerationMethods", [])]
        elif cfg.provider == "openai":
            resp = request(client, "GET", cfg.base_url.rstrip("/") + "/models", service="LLM (OpenAI-compatible)",
                           headers={"Authorization": f"Bearer {cfg.api_key}"})
            names = [m["id"] for m in resp.json().get("data", [])]
            if "api.openai.com" in cfg.base_url:  # OpenAI chính chủ: chỉ model chat (bản -pro chỉ chạy Responses API)
                names = [n for n in names if n.startswith(OPENAI_CHAT_PREFIXES) and "-pro" not in n]
        else:
            raise LLMError(f"Nhà cung cấp LLM không hỗ trợ: {cfg.provider}")
    except APIError as e:
        raise LLMError(str(e)) from e
    names = [n for n in names if not any(w in n.lower() for w in SKIP_WORDS)]
    if not names:
        raise LLMError("Key hợp lệ nhưng không có model văn bản nào khả dụng.")
    return sorted(names, reverse=True)


def chat(cfg: LLMConfig, system: str, user: str, temperature: float = 0.7, client: httpx.Client | None = None,
         log=None, images: list[bytes] | None = None, json_mode: bool = False) -> str:
    """Gọi model chính; nếu vẫn quá tải sau khi đã thử lại và có model dự phòng → gọi model dự phòng (ghi WARN).
    images: ảnh JPG gửi kèm (AI xem cảnh). json_mode: yêu cầu model trả JSON."""
    if not cfg.api_key:
        raise LLMError("Chưa nhập API key LLM trong Cài đặt.")
    client = client or httpx.Client(timeout=120)
    fallback = cfg.fallback_model.strip()
    args = (system, user, temperature, client, log, images or [], json_mode)
    try:
        return _chat_once(cfg, *args)
    except LLMError as e:
        status = getattr(e.__cause__, "status", None)
        if not fallback or fallback == cfg.model or status not in OVERLOAD_STATUS:
            raise
        if log:
            log(f"Model {cfg.model} vẫn lỗi HTTP {status} sau khi thử lại → chuyển sang model dự phòng {fallback}")
    try:
        return _chat_once(replace(cfg, model=fallback), *args)
    except LLMError as e2:
        raise LLMError(f"Cả model chính {cfg.model} và model dự phòng {fallback} đều lỗi. Lỗi dự phòng: {e2}") from e2


def _chat_once(cfg: LLMConfig, system: str, user: str, temperature: float, client: httpx.Client, log,
               images: list[bytes], json_mode: bool) -> str:
    b64 = [base64.b64encode(img).decode() for img in images]
    try:
        if cfg.provider == "gemini":
            gen = {"temperature": temperature} | ({"responseMimeType": "application/json"} if json_mode else {})
            parts = [{"text": user}, *[{"inline_data": {"mime_type": "image/jpeg", "data": d}} for d in b64]]
            resp = post(client, GEMINI_URL.format(model=cfg.model), service=f"Gemini ({cfg.model})", log=log,
                        headers={"x-goog-api-key": cfg.api_key},
                        json={"systemInstruction": {"parts": [{"text": system}]},
                              "contents": [{"role": "user", "parts": parts}], "generationConfig": gen})
            data = resp.json()
            try:
                text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            except (KeyError, IndexError) as e:
                raise LLMError(f"Gemini trả về dữ liệu không có nội dung: {str(data)[:300]}") from e
        elif cfg.provider == "openai":
            content = user if not b64 else [{"type": "text", "text": user}, *[
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{d}", "detail": "low"}} for d in b64]]
            body = {"model": cfg.model, "temperature": temperature,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}]}
            if json_mode and "api.openai.com" in cfg.base_url:
                body["response_format"] = {"type": "json_object"}
            url = cfg.base_url.rstrip("/") + "/chat/completions"
            kw = dict(service=f"LLM ({cfg.model})", log=log, headers={"Authorization": f"Bearer {cfg.api_key}"})
            try:
                resp = post(client, url, json=body, **kw)
            except APIError as e:
                # Model đời mới (gpt-5, o-series) chỉ nhận temperature mặc định → gửi lại không kèm temperature.
                if e.status != 400 or "temperature" not in str(e):
                    raise
                if log:
                    log(f"{cfg.model} không nhận tham số temperature → gửi lại với mặc định của model")
                body.pop("temperature")
                resp = post(client, url, json=body, **kw)
            data = resp.json()
            try:
                text = data["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError) as e:
                raise LLMError(f"LLM trả về dữ liệu không có nội dung: {str(data)[:300]}") from e
        else:
            raise LLMError(f"Nhà cung cấp LLM không hỗ trợ: {cfg.provider}")
    except APIError as e:
        raise LLMError(str(e)) from e
    text = re.sub(r"^```\w*\n?|\n?```$", "", text.strip()).strip()
    if not text:
        raise LLMError("LLM trả về nội dung rỗng.")
    return text


def parse_json(text: str) -> dict:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMError(f"LLM không trả về JSON hợp lệ: {text[:200]}") from e
    if not isinstance(data, dict):
        raise LLMError(f"LLM trả về JSON không phải object: {text[:200]}")
    return data



TAGS_FILE = Path(__file__).with_name("voice_tags.json")
FILLER_STEP = {"Ít": 4, "Vừa": 2, "Nhiều": 1}  # cứ mỗi N câu chèn 1 từ đệm


def voice_tags() -> dict[str, list[list[str]]]:
    return json.loads(TAGS_FILE.read_text(encoding="utf-8"))


def allowed_tags() -> set[str]:
    return {t for items in voice_tags().values() for t, _ in items}


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?…])\s+|\n+", text.strip()) if s.strip()]


def filler_slots(n_sent: int, level: str) -> list[int]:
    """Vị trí câu được chèn từ đệm: bỏ câu mở đầu, cách đều theo mức; ít nhất 1 chỗ."""
    step = FILLER_STEP.get(level)
    if not step or not n_sent:
        return []
    return list(range(1, n_sent, step)) or [0]


def count_fillers(text: str, fillers: list[str]) -> int:
    low = unicodedata.normalize("NFC", plain_text(text)).lower()
    return sum(low.count(unicodedata.normalize("NFC", f).lower()) for f in fillers if f.strip())


def insert_fillers(text: str, fillers: list[str], level: str, rng: random.Random) -> tuple[str, int]:
    """Chèn theo luật (dự phòng khi LLM không chèn): đầu câu, sau tag cảm xúc, không lặp từ liền nhau."""
    pool = [f.strip() for f in fillers if f.strip()]
    sents = sentences(text)
    slots = filler_slots(len(sents), level) if pool else []
    prev = None
    for i in slots:
        f = rng.choice([x for x in pool if x != prev] or pool)
        tags, rest = re.match(r"^((?:\[[^\]]*\]\s*)*)(.*)$", sents[i], re.S).groups()
        sents[i] = f"{tags}{f[0].upper()}{f[1:]}, {rest[:1].lower()}{rest[1:]}"
        prev = f
    return " ".join(sents), len(slots)


def library_words(marked: str) -> int:
    """Số từ thuộc các câu mẫu thư viện giọng được chèn nguyên văn (được phép, không tính vào giới hạn 15%)."""
    wm = words(plain_text(marked))
    samples = sorted({tuple(words(ex)) for items in voice_tags().values() for _, ex in items if words(ex)},
                     key=len, reverse=True)
    used, total = [False] * len(wm), 0
    for sm in samples:
        n = len(sm)
        for i in range(len(wm) - n + 1):
            if tuple(wm[i:i + n]) == sm and not any(used[i:i + n]):
                used[i:i + n] = [True] * n
                total += n
    return total


def check_kept(original: str, marked: str, extra_ratio: float = 0.15, allowance: int = 0) -> None:
    """Mọi từ của kịch bản gốc phải còn nguyên, đúng thứ tự; phần thêm ≤ extra_ratio (+ allowance từ đệm)."""
    wo, wm = words(plain_text(original)), words(plain_text(marked))
    pos, missing = 0, []
    for w in wo:  # subsequence: tìm từng từ gốc theo thứ tự trong bản đã đánh dấu
        try:
            pos = wm.index(w, pos) + 1
        except ValueError:
            missing.append(w)
    if missing:
        raise LLMError(f"LLM đã làm mất/đổi {len(missing)} từ của kịch bản gốc (ví dụ: “{' '.join(missing[:6])}”). "
                       "Hãy thử lại hoặc tắt nhấn nhá.")
    extra, limit = len(wm) - len(wo), math.ceil(extra_ratio * len(wo)) + allowance
    if extra > limit:
        raise LLMError(f"LLM chèn thêm {extra} từ (giới hạn {limit}) khi nhấn nhá. Hãy thử lại hoặc tắt nhấn nhá.")


EMPHASIS_SYSTEM = """Bạn là đạo diễn lồng tiếng tiếng Việt kiểu TikTok cho giọng ElevenLabs v3.
Nhiệm vụ: thêm chỉ dẫn cảm xúc và câu cảm thán vào kịch bản. GIỮ NGUYÊN mọi từ của kịch bản gốc, đúng thứ tự.
Chỉ được dùng các tag trong thư viện dưới đây (viết đúng dạng [tag]), đặt trước câu/cụm áp dụng.
Có thể chèn câu cảm thán mẫu đi kèm tag ở chỗ hợp ngữ cảnh: mở đầu dùng nhóm "Mở đầu", chỗ hài dùng nhóm "Cười",
chỗ khoe sản phẩm dùng [excited]/[amazed]... Phần chèn thêm tối đa 15% số từ. Có thể dùng [pause:X] (X = 0.2–2.0 giây).
{fillers}
Thư viện tag (tag → câu mẫu):
{lib}
Chỉ trả về kịch bản đã đánh dấu, không giải thích."""


def emphasize(cfg: LLMConfig, script: str, fillers: list[str] = (), level: str = "Tắt",
              client: httpx.Client | None = None, log=None) -> str:
    lib = "\n".join(f"- {g}: " + "; ".join(f"[{t}] {ex}".strip() for t, ex in items) for g, items in voice_tags().items())
    pool = [f for f in fillers if f.strip()]
    n = len(filler_slots(len(sentences(script)), level)) if pool else 0
    rule = (f"Chèn khoảng {n} từ đệm, CHỈ chọn trong danh sách: {', '.join(pool)}. Đặt đầu câu, hợp ngữ cảnh, "
            "không chèn ở 2 câu liền nhau." if n else "Không chèn từ đệm hay từ thô tục.")
    marked = chat(cfg, EMPHASIS_SYSTEM.format(fillers=rule, lib=lib), script, temperature=0.4, client=client, log=log)
    ok = allowed_tags()
    bad = sorted({m.group(1).strip().lower() for m in TAG_RE.finditer(marked)} - ok)
    if bad:
        marked = TAG_RE.sub(lambda m: m.group(0) if m.group(1).strip().lower() in ok else " ", marked)
        if log:
            log(f"Bỏ tag ngoài thư viện giọng: {', '.join(bad)}")
    longest = max((len(words(f)) for f in pool), default=0)
    check_kept(script, marked, allowance=n * longest + library_words(marked))
    return marked


FIT_SYSTEM = """Bạn là biên kịch video ngắn tiếng Việt.
Viết lại kịch bản để đọc vừa khoảng {sec} giây, tức khoảng {n} từ (sai lệch tối đa 10%).
Giữ thông điệp chính và mọi thông tin sản phẩm (tên, số liệu). KHÔNG bịa thông tin mới.
Dài thì rút gọn; ngắn thì triển khai rõ hơn các ý đã có hoặc thêm câu kêu gọi hành động.
Nếu kịch bản có tag dạng [xxx] hoặc [pause:X] thì giữ các tag đó ở vị trí tương ứng.
Chỉ trả về kịch bản, không giải thích."""


def fit_length(cfg: LLMConfig, script: str, seconds: float, target_words: int,
               client: httpx.Client | None = None, log=None) -> str:
    return chat(cfg, FIT_SYSTEM.format(sec=round(seconds), n=target_words), script, temperature=0.5,
                client=client, log=log)


VARIANT_SYSTEM = """Bạn là biên kịch video ngắn tiếng Việt.
Viết lại kịch bản: GIỮ NGUYÊN thông điệp chính và thông tin, độ dài {length},
nhưng ĐỔI cách mở đầu (câu đầu tiên hoàn toàn khác) và diễn đạt bằng từ ngữ, cấu trúc câu khác.
Không thêm thông tin mới. Chỉ trả về kịch bản mới, không giải thích, không đánh dấu."""

SIMILAR_SYSTEM = """Bạn là biên kịch video ngắn tiếng Việt.
Viết lại kịch bản sao cho GIỐNG bản gốc khoảng {pct}% về câu chữ: giữ lại phần lớn câu gốc, chỉ đổi một phần
từ ngữ / thứ tự ý. Giữ thông tin, độ dài {length}. Không thêm thông tin mới.
Chỉ trả về kịch bản mới, không giải thích, không đánh dấu."""


def make_variants(cfg: LLMConfig, script: str, count: int, threshold: float = 0.6, attempts: int = 5,
                  client: httpx.Client | None = None, log=print, llm_log=None, target_words: int | None = None,
                  low: float = 0.0) -> list[str]:
    """Sinh `count` bản biến tấu: độ giống < threshold so với bản gốc và các bản trước.
    low > 0 (làm clip tương tự): độ giống với bản gốc phải ≥ low; khi đó không ép đổi câu mở đầu.
    Không đạt sau `attempts` lần → dùng bản gần yêu cầu nhất và ghi cảnh báo (không dừng cả job)."""
    length = f"khoảng {target_words} từ" if target_words else "tương đương bản gốc"
    system = (SIMILAR_SYSTEM.format(pct=round((low + threshold) * 50), length=length) if low
              else VARIANT_SYSTEM.format(length=length))
    accepted = [script]
    warn = llm_log or log
    for i in range(count):
        feedback, best = "", None
        for attempt in range(1, attempts + 1):
            others = "\n\n".join(f"--- Bản đã có {j + 1} ---\n{t}" for j, t in enumerate(accepted))
            user = f"Kịch bản gốc:\n{script}\n\nCác bản đã có (KHÔNG được giống y hệt):\n{others}{feedback}"
            cand = chat(cfg, system, user, temperature=0.95, client=client, log=llm_log)
            worst = max(similarity(cand, t) for t in accepted)
            base = similarity(cand, script)
            same_open = not low and any(opening(cand) == opening(t) for t in accepted)
            miss = max(0.0, worst - threshold + 1e-9) + max(0.0, low - base) + (0.05 if same_open else 0.0)
            if best is None or miss < best[0]:
                best = (miss, cand, base, worst, same_open)
            if worst < threshold and base >= low and not same_open:
                accepted.append(cand)
                log(f"Biến tấu clip {i + 2}: giống bản gốc {base:.0%}, tối đa {worst:.0%} (lần thử {attempt})")
                break
            why = (f"khác bản gốc quá (giống {base:.0%}, cần ≥ {low:.0%}) — giữ nhiều câu chữ gốc hơn" if base < low
                   else f"giống {worst:.0%} (giới hạn {threshold:.0%}){' và trùng câu mở đầu' if same_open else ''}"
                        " — viết khác nhiều hơn")
            feedback = f"\n\nLần trước bị loại vì {why}."
        else:
            _, cand, base, worst, same_open = best
            accepted.append(cand)
            warn(f"Biến tấu clip {i + 2}: sau {attempts} lần vẫn chưa đạt (giống bản gốc {base:.0%}, tối đa {worst:.0%}"
                 f"{', trùng câu mở đầu' if same_open else ''}; yêu cầu trong [{low:.0%}, {threshold:.0%})) "
                 "→ dùng bản gần yêu cầu nhất.")
    return accepted[1:]
