import re

# Do melhor ponto de quebra para o pior.
BREAKS = [re.compile(pattern) for pattern in (r"\n\s*\n", r"\n", r"(?<=[.!?…])\s", r"\s")]


def _break_point(text: str, start: int, limit: int) -> int:
    """Última quebra natural na segunda metade do trecho, ou o próprio limite."""
    for pattern in BREAKS:
        matches = list(pattern.finditer(text, start + (limit - start) // 2, limit))
        if matches:
            return matches[-1].end()
    return limit


def split_text(text: str, max_chars: int = 1200, overlap_chars: int = 150) -> list[str]:
    chunks = []
    start = 0
    while True:
        end = start + max_chars
        end = len(text) if end >= len(text) else _break_point(text, start, end)
        if chunk := text[start:end].strip():
            chunks.append(chunk)
        if end == len(text):
            return chunks
        # O próximo trecho repete o fim deste, começando em uma palavra inteira.
        space = re.compile(r"\s").search(text, max(end - overlap_chars, start + 1), end)
        start = space.end() if space and overlap_chars else end
