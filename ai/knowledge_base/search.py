# Simple keyword search over the KVIC manual chunks (BM25 scoring, no extra packages)
import json
import math
import os
import re
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))

STOP = set("""the a an and or of to in on for with is are was were be been it this that these those at by
from as if then than can will should may must not no do does did you your we our they their there
when what which how about into over under more most""".split())


def stem(word):
    # very small stemmer: bees -> bee, extracting -> extract, boxes -> box
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def tokens(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [stem(w) for w in words if w not in STOP and len(w) > 1]


def good_chunk(text):
    # drop table fragments: too few words, or too few letters
    no_space = re.sub(r"\s", "", text)
    letters = sum(ch.isalpha() for ch in no_space)
    return len(text.split()) >= 12 and letters / max(1, len(no_space)) >= 0.6


class ManualSearch:
    def __init__(self, path=None, k1=1.5, b=0.75):
        path = path or os.path.join(HERE, "kvic_chunks.json")
        with open(path, encoding="utf-8") as f:
            chunks = json.load(f)
        self.chunks = [c for c in chunks if good_chunk(c["text"])]
        self.k1, self.b = k1, b
        self.docs = [Counter(tokens(c["text"])) for c in self.chunks]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg_len = sum(self.lengths) / max(1, len(self.lengths))
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def search(self, query, top_k=3, min_coverage=0.5):
        q = tokens(query)
        uniq = set(q)
        scored = []
        for i, d in enumerate(self.docs):
            score = 0.0
            for t in q:
                if t in d:
                    tf = d[t]
                    norm = tf + self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg_len)
                    score += self.idf[t] * tf * (self.k1 + 1) / norm
            coverage = len(uniq & set(d.keys())) / max(1, len(uniq))   # share of query words found
            if score > 0 and coverage >= min_coverage:
                scored.append((score, coverage, i))
        scored.sort(reverse=True)
        return [
            {"page": self.chunks[i]["page"], "chunk_id": self.chunks[i]["id"],
             "score": round(s, 2), "coverage": round(cov, 2), "text": self.chunks[i]["text"]}
            for s, cov, i in scored[:top_k]
        ]


if __name__ == "__main__":
    ms = ManualSearch()
    print("Chunks kept:", len(ms.chunks))
    for q in ["training for beneficiaries", "eligibility age limit", "tool kit bee veil smoker",
              "handholding support after training", "when to extract honey",
              "price of bananas in the market"]:
        print("\nQUERY:", q)
        results = ms.search(q)
        if not results:
            print("  (nothing found)")
        for r in results:
            print(f"  page {r['page']}  score {r['score']}  coverage {r['coverage']}: {r['text'][:110]}...")

class HoneyChainSearch:
    def __init__(self, path=None):
        path = path or os.path.join(HERE, "honeychain_knowledge.txt")
        with open(path, encoding="utf-8") as f:
            self.text = f.read()

    def search(self, query, top_k=3):
        terms = set(tokens(query))
        if not terms:
            return []

        paragraphs = [
            p.strip() for p in re.split(r"\n\s*\n", self.text)
            if p.strip()
        ]

        scored = []
        for paragraph in paragraphs:
            paragraph_terms = set(tokens(paragraph))
            score = len(terms & paragraph_terms)
            if score > 0:
                scored.append((score, paragraph))

        scored.sort(key=lambda item: item[0], reverse=True)

        return [
            {"page": "Project knowledge", "text": paragraph}
            for score, paragraph in scored[:top_k]
        ]
class DiseaseSearch:
    def __init__(self, path=None):
        path = path or os.path.join(HERE, "disease_knowledge.txt")
        with open(path, encoding="utf-8") as f:
            self.text = f.read()

    def search(self, query, top_k=3):
        terms = set(tokens(query))
        if not terms:
            return []

        paragraphs = [
            p.strip() for p in re.split(r"\n\s*\n", self.text)
            if p.strip()
        ]

        scored = []
        for paragraph in paragraphs:
            paragraph_terms = set(tokens(paragraph))
            score = len(terms & paragraph_terms)
            if score > 0:
                scored.append((score, paragraph))

        scored.sort(key=lambda item: item[0], reverse=True)

        return [
            {"page": "Disease knowledge", "text": paragraph}
            for score, paragraph in scored[:top_k]
        ]
