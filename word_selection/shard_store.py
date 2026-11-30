"""Shard-backed stand-ins for ConceptIndex and WiktionaryDB (same methods, same values).

Selected by WS_BACKEND=shards (word_selection/backend.py); the values are the LMDB value
bytes unchanged, decoded by the same functions, so a lookup answers exactly what the LMDB
answers. Used by the static web Word Selector (web_selector/) and its parity test.
"""

import unicodedata

from . import backend
from .concept_index import _HARAKAT, etym_norm, unpack


class ShardConceptIndex:
    """ConceptIndex over the concepts/* shard families."""

    def _get(self, db, k):
        v = backend.get(f"concepts/{db}", k)
        return unpack(v) if v is not None else None

    def translations(self, word, pos):
        return self._get("translations", f"{word}\x00{pos}") or {}

    def trans_qids(self, word, pos):
        return self._get("trans_qid", f"{word}\x00{pos}") or {}

    def headword_pos(self, word):
        return backend.keys_with_prefix("concepts/translations", word)

    def qid(self, q):
        return self._get("qid", q) or []

    def tables_listing(self, lang, word):
        for w in dict.fromkeys([word, word.lower()]):
            v = self._get("reverse", f"{lang}\x00{w}")
            if v:
                return v
        return []

    def reverse_words(self, code):
        """Every word of a translation code that some English table lists (LMDB order)."""
        return backend.file_json(f"listed_words/{code}.json") or []

    def descendants(self, src_lang, term):
        return self._get("etym_reverse", f"{src_lang}\x00{etym_norm(src_lang, term)}") or []

    def parts(self, lang, word):
        for w in dict.fromkeys([word, word.lower()]):
            v = self._get("parts", f"{lang}\x00{w}")
            if v:
                return v
        return []

    def entries(self, lang, word):
        bare = _HARAKAT.sub("", word)
        variants = [word, word.lower(), word[:1].upper() + word[1:], bare,
                    unicodedata.normalize("NFC", word), unicodedata.normalize("NFD", word)]
        for w in dict.fromkeys(variants):
            v = self._get("entries", f"{lang}\x00{w}")
            if v:
                return v
        return []

    def close(self):
        pass


class ShardWiktionaryDB:
    """WiktionaryDB (read side) over the <edition>/translations and <edition>/senses shards."""

    def __init__(self, edition):
        self.edition = edition

    def get_translations(self, word, pos, senses=None):
        from wiktionary_db import deserialize_translations
        v = backend.get(f"{self.edition}/translations", f"{word}\x00{pos}")
        return None if v is None else deserialize_translations(v, senses)

    def get_senses(self, word, pos):
        from wiktionary_db import deserialize_senses
        v = backend.get(f"{self.edition}/senses", f"{word}\x00{pos}")
        return None if v is None else deserialize_senses(v)

    def keys(self, word, table="translations"):
        return backend.keys_with_prefix(f"{self.edition}/{table}", word)

    def close(self):
        pass


class ShardDict:
    """A {key: value} table shipped as a kv/<name> family (plurals, pronunciations):
    only .get(), which is all its callers use."""

    def __init__(self, family):
        self.family = family

    def get(self, key, default=None):
        v = backend.get(self.family, key)
        return default if v is None else unpack(v)
