"""Index tìm kiếm BM25 thuần Python — không cần GPU/thư viện ngoài.

Đủ nhẹ cho RAG trên vài chứng từ. Bản production có thể thay bằng embedding local
(bge-m3...) mà không đổi interface search().
"""
from __future__ import annotations

import math
import re
from collections import Counter


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[0-9A-Za-zÀ-ỹ./-]+", (text or "").lower())


def _chunk(text: str, source: str, size: int = 60, overlap: int = 15) -> list[dict]:
    """Chia theo dòng, gộp thành đoạn ~size token, có overlap."""
    chunks, buf, count = [], [], 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        toks = len(_tokenize(line))
        buf.append(line)
        count += toks
        if count >= size:
            chunks.append(" ".join(buf))
            buf = buf[-max(1, overlap // 10):]
            count = sum(len(_tokenize(b)) for b in buf)
    if buf:
        chunks.append(" ".join(buf))
    return [{"text": c, "source": source} for c in chunks]


class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs: list[dict] = []
        self.tokens: list[list[str]] = []
        self.df: Counter = Counter()
        self.avgdl: float = 0.0

    def add(self, text: str, source: str):
        for ch in _chunk(text, source):
            toks = _tokenize(ch["text"])
            if not toks:
                continue
            self.docs.append(ch)
            self.tokens.append(toks)
            for t in set(toks):
                self.df[t] += 1
        lengths = [len(t) for t in self.tokens]
        self.avgdl = (sum(lengths) / len(lengths)) if lengths else 0.0

    def search(self, query: str, top_k: int = 4) -> list[dict]:
        if not self.docs:
            return []
        q = _tokenize(query)
        N = len(self.docs)
        scored = []
        for i, toks in enumerate(self.tokens):
            tf = Counter(toks)
            dl = len(toks)
            score = 0.0
            for term in q:
                if term not in tf:
                    continue
                idf = math.log(1 + (N - self.df[term] + 0.5) / (self.df[term] + 0.5))
                num = tf[term] * (self.k1 + 1)
                den = tf[term] + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1))
                score += idf * num / den
            if score > 0:
                scored.append((score, i))
        scored.sort(reverse=True)
        return [{**self.docs[i], "score": round(s, 3)} for s, i in scored[:top_k]]
