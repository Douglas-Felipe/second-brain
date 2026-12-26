import re

CITATION = re.compile(r"\[#\d+(?:\s*,\s*#?\d+)*\]")
# Começo de citação que ainda pode se completar no próximo pedaço.
UNFINISHED = re.compile(r"\[(?:#[\d,#\s]{0,100})?$")


class CitationFilter:
    """Remove do texto, enquanto ele chega, citações de entradas que não foram lidas."""

    def __init__(self, allowed: set[int]) -> None:
        self._allowed = allowed
        self._held = ""
        self.cited: set[int] = set()

    def feed(self, text: str) -> str:
        text = self._held + text
        unfinished = UNFINISHED.search(text)
        cut = unfinished.start() if unfinished else len(text)
        self._held = text[cut:]
        return CITATION.sub(self._check, text[:cut])

    def finish(self) -> str:
        held, self._held = self._held, ""
        return "" if held.startswith("[#") else held

    def _check(self, match: re.Match[str]) -> str:
        valid = [
            entry_id
            for entry_id in map(int, re.findall(r"\d+", match.group()))
            if entry_id in self._allowed
        ]
        self.cited.update(valid)
        return "".join(f"[#{entry_id}]" for entry_id in valid)
