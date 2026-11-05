#!/usr/bin/env python3
"""Return raw documentation passages with a URL and version, not a generated summary.

Context is a hard cost, so the whole response has a character budget. A cut that lands
inside a code block extends a little, so an install command comes back whole.
search() is a stub: connect it to your own index.
"""

import json
import sys

BUDGET = 3600  # characters for the whole response
PASSAGE_MAX = 900
PASSAGE_HARD_MAX = 1500


def search(query: str, n: int) -> list[dict]:
    """Return up to n hits shaped like {"url", "version", "text"}."""
    raise NotImplementedError("connect your search backend here")


def cut_passage(text: str) -> str:
    if len(text) <= PASSAGE_MAX:
        return text
    cut = text[:PASSAGE_MAX]
    if cut.count("```") % 2:
        end = text.find("```", PASSAGE_MAX)
        if end != -1 and end + 3 <= PASSAGE_HARD_MAX:
            cut = text[:end + 3]
    return cut


def build_response(hits: list[dict]) -> dict:
    out = {"passages": [], "dropped": 0}
    for hit in hits:
        text = cut_passage(hit["text"])
        item = {"url": hit["url"], "version": hit["version"], "truncated": text != hit["text"], "text": text}
        if len(json.dumps({**out, "passages": [*out["passages"], item]})) > BUDGET - 20:
            out["dropped"] += 1
            continue
        out["passages"].append(item)
    return out


if __name__ == "__main__":
    print(json.dumps(build_response(search(" ".join(sys.argv[1:]), 2)), ensure_ascii=False))
