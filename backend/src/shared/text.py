"""One way to compare the words a person types with the names the stores write."""

# The same pairs feed PostgreSQL's translate(), so a query and the code agree on every letter.
ACCENTED = "áéíóúüñ"
PLAIN = "aeiouun"
_TO_PLAIN = str.maketrans(ACCENTED, PLAIN)


def fold(text: str) -> str:
    """Lowercase and with no accents: "Tecnología" and "Tecnologia" are one department."""
    return text.lower().translate(_TO_PLAIN)
