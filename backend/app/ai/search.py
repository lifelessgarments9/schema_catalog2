from collections import Counter
import math
import re


def cosine_similarity(a: list, b: list) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class DeviceSearcher:

    TOP_K = 3

    MAX_SINGLE_TERM_HITS = 15
    _TRANSLIT = str.maketrans(dict(zip(
        "абвгдежзийклмнопрстуфхцчшщъыьэюя",
        "a b v g d e zh z i y k l m n o p r s t u f kh ts ch sh shch ъ y ь e yu ya".split(),
    )))

    @classmethod
    def _terms(cls, text):
        result = []
        for word in re.findall(r"[a-zа-я0-9]+", text.casefold().replace("ё", "е")):
            if word in {"для", "как", "что", "или", "под", "при", "без", "есть", "мне", "вас"}:
                continue
            if re.fullmatch(r"[а-я]{5,}", word):
                # Compare common noun forms while keeping at least four letters.
                word = re.sub(r"(?<=....)(?:ами|ями|ах|ях|ов|ев|ей|ом|ем|ам|ям|[аяыиуеюь])$", "", word)
            result.append(word.translate(cls._TRANSLIT).replace("ъ", "").replace("ь", ""))
        return result

    def match_names(self, message):
        """Rank available titles by shared terms, preferring distinctive matches."""
        from app.catalog.models import Device

        query = {w for w in self._terms(message) if len(w) >= 3 and not w.isdigit()}
        if not query:
            return []

        available = Device.objects.filter(is_available=True)
        candidates = []
        frequency = Counter()
        for pk, name in available.values_list("pk", "name"):
            words = self._terms(name)
            shared = query.intersection(words)
            if shared:
                frequency.update(shared)
                candidates.append((pk, name, words, shared))

        ranked = []
        for pk, name, words, shared in candidates:
            # A common word alone is weak evidence. Leave it to semantic search.
            if len(shared) == 1 and min(frequency[w] for w in shared) > self.MAX_SINGLE_TERM_HITS:
                continue
            weight = sum(1 / frequency[w] for w in shared)
            first = min(i for i, word in enumerate(words) if word in shared)
            ranked.append((-len(shared), -weight, first, len(words), pk, name.casefold()))

        selected = []
        seen = set()
        for *_, pk, name in sorted(ranked):
            if name in seen:
                continue
            seen.add(name)
            selected.append(pk)
            if len(selected) == self.TOP_K:
                break
        matches = available.in_bulk(selected)
        return [(matches[pk], None) for pk in selected if pk in matches]

    def search(self, query_embedding: list, top_k: int = None) -> list:
        from app.catalog.models import Device

        if top_k is None or top_k > 5:
            top_k = self.TOP_K

        devices = Device.objects.filter(is_available=True).exclude(embedding=[])

        scored = []
        for device in devices:
            emb = device.embedding
            if not emb or len(emb) != len(query_embedding):
                continue
            score = cosine_similarity(query_embedding, emb)
            scored.append((device, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]
