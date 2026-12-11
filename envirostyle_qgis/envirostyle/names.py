"""Readable names for layers in legends (pure Python)."""
import re


def readable_name(name):
    """'green_spaces' -> 'Green spaces', 'rischio-idraulico' -> 'Rischio idraulico'.

    Names that already have capitals or spaces are left as the author wrote them."""
    text = str(name or '').strip()
    if not text or (' ' in text and text != text.lower()):
        return text
    if not re.search(r'[_\-]', text) and text != text.lower():
        return text
    words = re.sub(r'[_\-]+', ' ', text).split()
    if not words:
        return text
    plain = ' '.join(words)
    return plain[:1].upper() + plain[1:]
