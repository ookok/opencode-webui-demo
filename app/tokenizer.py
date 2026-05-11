_enc = None


def _get_enc():
    global _enc
    if _enc is None:
        try:
            import tiktoken
            _enc = tiktoken.get_encoding("cl100k_base")
        except Exception:
            pass
    return _enc


def count_tokens(text: str) -> int:
    if not text:
        return 0
    enc = _get_enc()
    if enc is not None:
        return len(enc.encode(text))
    ascii_chars = sum(1 for c in text if ord(c) < 128)
    non_ascii = len(text) - ascii_chars
    return int(ascii_chars / 4 + non_ascii / 1.5)
