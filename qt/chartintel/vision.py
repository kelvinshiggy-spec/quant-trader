"""OPTIONAL chart-screenshot reading. Off by default; never required; never trusted over OHLCV.

Backends (config "vision": {"backend": ...}):
  none    (default) no image analysis
  ollama  a LOCAL open-source vision model served by Ollama (free; e.g. `ollama pull llava` or `qwen2.5vl`)
          at http://127.0.0.1:11434. Nothing leaves the computer. Nothing is installed by this code.

The model is asked for labels from a FIXED vocabulary only. Any number it returns is discarded (prices come only
from bars). Each label is then cross-checked against the deterministic OHLCV facts; contradicted labels are
dropped and reported. Vision output feeds explanations and the report; it has zero weight in the score and
can never create, enlarge or un-veto a trade.
"""
from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass, field

log = logging.getLogger("chartintel.vision")

VOCAB = {
    "trend": {"up", "down", "sideways"},
    "patterns": {"double_top", "double_bottom", "triangle", "bull_flag", "bear_flag", "head_and_shoulders",
                 "inverse_head_and_shoulders", "wedge", "channel", "none"},
    "structure": {"bos_up", "bos_down", "choch_up", "choch_down", "none"},
}
PROMPT = ("You are reading a candlestick chart image. Reply with JSON only, no prose, using ONLY these values: "
          + json.dumps({k: sorted(v) for k, v in VOCAB.items()})
          + ' Format: {"trend": "...", "patterns": ["..."], "structure": "..."}. Do not output any prices or numbers.')


@dataclass
class VisionReading:
    available: bool
    backend: str
    labels: dict = field(default_factory=dict)
    dropped: list = field(default_factory=list)
    note: str = ""


def _sanitize(raw: dict) -> tuple[dict, list]:
    out, dropped = {}, []
    t = str(raw.get("trend", "")).lower()
    if t in VOCAB["trend"]:
        out["trend"] = t
    elif t:
        dropped.append(f"trend '{t}' not in vocabulary")
    pats = raw.get("patterns") or []
    if isinstance(pats, str):
        pats = [pats]
    out["patterns"] = [p for p in (str(x).lower() for x in pats) if p in VOCAB["patterns"] and p != "none"]
    dropped += [f"pattern '{p}' not in vocabulary" for p in (str(x).lower() for x in pats) if p not in VOCAB["patterns"]]
    st = str(raw.get("structure", "")).lower()
    if st in VOCAB["structure"] and st != "none":
        out["structure"] = st
    return out, dropped


def cross_check(labels: dict, facts_row, base_tf: str = "5m") -> tuple[dict, list]:
    """Drop vision labels that contradict OHLCV-computed facts."""
    keep, dropped = dict(labels), []
    tr = facts_row.get(f"{base_tf}_trend") if hasattr(facts_row, "get") else None
    if "trend" in keep and tr is not None:
        want = {1.0: "up", -1.0: "down", 0.0: "sideways"}.get(float(tr))
        if want and keep["trend"] != want and not (keep["trend"] == "sideways"):
            dropped.append(f"vision trend '{keep['trend']}' contradicts computed trend '{want}'")
            keep.pop("trend")
    if "structure" in keep:
        lb = facts_row.get(f"{base_tf}_last_break") if hasattr(facts_row, "get") else None
        if lb is not None and float(lb) != 0 and keep["structure"].endswith("_up") != (float(lb) > 0):
            dropped.append(f"vision structure '{keep['structure']}' contradicts the last computed break")
            keep.pop("structure")
    return keep, dropped


class VisionAnalyzer:
    def __init__(self, cfg: dict | None = None, http=None):
        cfg = cfg or {}
        self.backend = cfg.get("backend", "none")
        self.url = cfg.get("url", "http://127.0.0.1:11434/api/generate")
        self.model = cfg.get("model", "llava")
        self.timeout = float(cfg.get("timeout_s", 30))
        self.http = http

    def read(self, image_bytes: bytes, facts_row=None, base_tf: str = "5m") -> VisionReading:
        if self.backend == "none":
            return VisionReading(False, "none", note="vision disabled (default); OHLCV analysis only")
        if self.backend != "ollama":
            return VisionReading(False, self.backend, note=f"unsupported backend {self.backend!r}")
        try:
            http = self.http
            if http is None:  # pragma: no cover - real local call
                import httpx
                http = httpx.Client(timeout=self.timeout)
            r = http.post(self.url, json={"model": self.model, "prompt": PROMPT, "stream": False, "format": "json",
                                          "images": [base64.b64encode(image_bytes).decode()]})
            r.raise_for_status()
            raw = json.loads(r.json().get("response", "{}"))
        except Exception as e:  # noqa: BLE001 - optional component: report, never guess
            return VisionReading(False, "ollama", note=f"vision model unavailable: {e}")
        labels, dropped = _sanitize(raw if isinstance(raw, dict) else {})
        if facts_row is not None:
            labels, d2 = cross_check(labels, facts_row, base_tf)
            dropped += d2
        return VisionReading(True, "ollama", labels, dropped, note="advisory only; zero weight in the score")
