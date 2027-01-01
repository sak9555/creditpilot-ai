"""Tiny retrieval over the RBI knowledge base (stdlib only). Every chunk has an id used as a citation."""
import math, os, re
from collections import Counter

KB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "rbi")
_STOP = set("the a an of to and or is are be in on for by with as at it this that from must shall".split())


def _stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def tokens(text):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP]


class KB:
    def __init__(self, kb_dir=KB_DIR):
        self.chunks = []
        for fn in sorted(os.listdir(kb_dir)):
            if not fn.endswith(".md") or fn == "README.md":
                continue
            raw = open(os.path.join(kb_dir, fn), encoding="utf-8").read().splitlines()
            title = raw[0].lstrip("# ").strip()
            meta = {l.split(":", 1)[0]: l.split(":", 1)[1].strip() for l in raw[1:4] if ":" in l}
            body = " ".join(l.strip() for l in raw[4:] if l.strip())
            self.chunks.append({"id": meta.get("id", fn[:-3]), "title": title,
                                "verification": meta.get("verification", "unknown"), "text": body})
        self.ids = {c["id"] for c in self.chunks}
        self._tok = [tokens(c["title"] + " " + c["text"]) for c in self.chunks]
        self._avg = sum(len(t) for t in self._tok) / max(len(self._tok), 1)
        df = Counter(w for t in self._tok for w in set(t))
        n = len(self._tok)
        self._idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}

    def search(self, query, k=3):
        q = tokens(query)
        scored = []
        for c, t in zip(self.chunks, self._tok):
            tf = Counter(t)
            s = sum(self._idf.get(w, 0) * tf[w] * 2.2 / (tf[w] + 1.2 * (0.25 + 0.75 * len(t) / self._avg))
                    for w in set(q) if w in tf)
            if s > 0:
                scored.append((s, c))
        scored.sort(key=lambda x: -x[0])
        return [{"id": c["id"], "title": c["title"], "verification": c["verification"],
                 "text": c["text"], "score": round(s, 3)} for s, c in scored[:k]]
