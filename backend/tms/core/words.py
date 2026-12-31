import unicodedata

ACCENTS = ("\u0300", "\u036f")


def plain_words(text: str) -> str:
    """The words of `text` in small letters without accents, one space apart.

    Both the search columns and what someone types into a search go through this,
    so they always agree, and nothing typed is left that PostgreSQL could take
    for an operator. Punctuation counts as a space. PostgreSQL's own parser
    would read "add/remove" as one file name and drop "<b>" as a tag.

    Migration s03 has a copy. Changing this means filling the columns again.
    """
    first, last = ACCENTS
    bare = "".join(c for c in unicodedata.normalize("NFKD", text) if not first <= c <= last)
    small = unicodedata.normalize("NFC", bare.casefold())
    return " ".join("".join(c if c.isalnum() else " " for c in small).split())
