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

    @staticmethod
    def _terms(text):
        text = text.casefold().replace("ё", "е")
        text = re.sub(r"\b(?:мп|mp)[ -]?3\b", "mp3", text)
        text = re.sub(r"\bардуино\b", "arduino", text)
        text = re.sub(r"\b(?:стерео|моно)?усилител(?:ь|я|и|ей|ю|ем|е|ям|ями|ях)\b", "усилитель", text)
        return re.findall(r"[a-zа-я0-9]+", text)

    def match_names(self, message):
        """Use explicit product names before falling back to vector retrieval."""
        from app.catalog.models import Device

        terms = self._terms(message)
        query = set(terms)
        # An accessory for Arduino is not a request for the board itself.
        if "для arduino" in " ".join(terms):
            query.discard("arduino")
        models = {
            word for word in query
            if len(word) >= 3 and re.search("[a-z]", word) and re.search("[0-9]", word)
        }
        anchors = models or query.intersection({"arduino", "усилитель"})
        if anchors == {"arduino"} and query.intersection({"shield", "шилд", "расширения", "датчик", "датчики"}):
            return []
        if not anchors:
            return []

        ranked = []
        available = Device.objects.filter(is_available=True)
        for pk, name in available.values_list("pk", "name"):
            words = self._terms(name)
            if not anchors.intersection(words):
                continue
            if anchors == {"arduino"} and (
                "shield" in words or "расширения" in words or (words[-1] == "arduino" and len(words) > 1)
            ):
                continue
            if anchors == {"усилитель"} and "микрофон" in words and "микрофон" not in query:
                continue
            overlap = len(query.intersection(words))
            ranked.append((-overlap, len(words), pk, name.casefold()))

        selected = []
        seen = set()
        for _, _, pk, name in sorted(ranked):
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
