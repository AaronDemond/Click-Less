"""Finder ranking. Only the single background worker touches the model."""
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from rapidfuzz.distance import DamerauLevenshtein


_ALIASES = {
    "reopen": "restore", "recover": "restore", "duplicate": "copy",
    "locate": "find", "search": "find", "remove": "delete", "quit": "exit",
    "refresh": "reload", "create": "new", "previous": "prev",
}


@lru_cache(maxsize=8192)
def words(text):
    return tuple(re.findall(r"\w+", text.casefold()))


def keyword_score(query, label):
    """Reserve the highest ranks for literal matches, including partial words."""
    if query == label:
        return 5
    if query in label:
        return 4 if label.startswith(query) else 3
    terms, tokens = words(query), words(label)
    if not terms:
        return 0
    score = 2
    for term in terms:
        if any(token.startswith(term) or _ALIASES.get(term, term) == _ALIASES.get(token, token)
               for token in tokens):
            continue
        if len(term) < 4 or not any(
            DamerauLevenshtein.distance(term, token, score_cutoff=1) <= 1
            for token in tokens if len(token) >= 4
        ):
            return 0
        score = 1
    return score


def rank(query, labels, similarities=()):
    """Return row indices, keeping the original app-first order on ties."""
    if not query:
        return list(range(len(labels)))
    # Short fragments are useful literal searches but unreliable semantic signals.
    threshold = 0.42 if len(words(query)) > 1 else 0.55
    if len(similarities) > 5:
        # Use the fifth result as a guide, never a count limit. Similar scores
        # stay together, and strong matches always clear the threshold.
        top = sorted(similarities, reverse=True)
        threshold = max(threshold, min(0.63, top[4] - 0.005))
    candidates = []
    for i, label in enumerate(labels):
        literal = keyword_score(query, label)
        similarity = float(similarities[i]) if len(similarities) else 0
        if not literal and similarity < threshold:
            continue
        candidates.append((literal, similarity, i))
    candidates.sort(key=lambda row: (-row[0], -row[1]))
    return [i for _, _, i in candidates]


# Give terse labels a little context while keeping the stored text unchanged.
_CONTEXT = {
    "zoom in": "make text bigger",
    "zoom out": "make text smaller",
    "paste": "put clipboard contents here",
    "copy": "copy selected text to clipboard",
    "find": "find text on this page",
    "print": "print on paper",
}


def describe(action):
    context = _CONTEXT.get(action.strip().casefold())
    return f"{action}: {context}" if context else action


class Encoder:
    def __init__(self):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.np = np
        assets = Path(__file__).with_name("assets")
        self.tokenizer = Tokenizer.from_file(str(assets / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(assets / "minilm.onnx"), options,
                                            providers=["CPUExecutionProvider"])
        self.cache = {}

    def encode(self, texts):
        np = self.np
        batch = self.tokenizer.encode_batch(texts)
        mask = np.asarray([x.attention_mask for x in batch], dtype=np.int64)
        inputs = dict(input_ids=np.asarray([x.ids for x in batch], dtype=np.int64),
                      attention_mask=mask, token_type_ids=np.zeros_like(mask))
        # MiniLM returns token vectors. Ignore padding, pool, then normalize for cosine.
        hidden = self.session.run(None, inputs)[0]
        pooled = (hidden * mask[:, :, None].astype(np.float32)).sum(axis=1)
        return pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9)

    def compare(self, query, actions, cancelled):
        missing = list(dict.fromkeys(a for a in actions if a not in self.cache))
        for start in range(0, len(missing), 16):
            if cancelled.is_set():
                return ()
            batch = missing[start:start + 16]
            self.cache.update(zip(batch, self.encode(batch)))
        if cancelled.is_set():
            return ()
        matrix = self.np.stack([self.cache[a] for a in actions])
        if len(self.cache) > 8192:
            self.cache = {a: self.cache[a] for a in actions[-4096:]}
        return matrix @ self.encode([query])[0]


worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Finder")


@lru_cache(maxsize=1)
def load_model():
    try:
        return Encoder()
    except Exception:
        logging.exception("Offline search unavailable. Using keyword search.")
        return None


def semantic_matches(query, labels, actions, cancelled):
    model = load_model()
    if model is None or cancelled.is_set():
        return None
    scores = model.compare(query, [describe(a) for a in actions], cancelled)
    return None if cancelled.is_set() else rank(query, labels, scores)
