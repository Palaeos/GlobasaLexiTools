---
license: cc-by-sa-4.0
language:
- en
- de
- fr
- es
- ja
- zh
pretty_name: Globasa Word Selector data (Wiktionary shards)
tags:
- wiktionary
- lexicography
- globasa
- constructed-language
---

# Globasa Word Selector data

Static data for the browser version of the Globasa **Word Selector**
(GlobasaLexiTools, `web_selector/`): the Wiktionary concept index and the German, French,
Spanish, Japanese and Chinese Wiktionary editions the Word Selector reads, cut into small
gzipped shards so the page fetches only what a concept needs.

Built by `web_selector/build_shards.py` from the repository's LMDB databases (themselves built
from wiktextract dumps of Wiktionary). Nothing here is edited by hand.

## Layout

- `manifest.json`: families, shard counts and sizes, whole files with sha256, build date.
- `<family>/<hh>/<n>.msgpack.gz`: gzip of a msgpack map {key: value bytes}; the values are the
  LMDB values unchanged (msgpack). Shard `n = crc32(group key) % shards`, `hh = n % 256` in hex.
  The group key is the key (`lang\0word`, a QID), except for the `word\0pos` tables
  (translations, trans_qid, an edition's translations/senses), grouped by word.
  - `concepts/*`: English Wiktionary translation tables (with romanizations), their
    Wikidata QIDs, a reverse index, entries of the 16 source languages (senses, IPA,
    romanizations, etymology links), etymology and compound-part indexes.
  - `de|fr|es|ja|zh/translations`, `.../senses`: that edition's own translation tables and senses.
  - `kv/plurals`, `kv/pronunciation_de|fr`: plural -> singular, edition pronunciations.
- `files/*.gz`: whole files: the Globasa word list, the methodology / Q&A / grammar pages
  (CC0, Globasa Team), Doxo passages (copyrighted works left out), the ja/zh gloss tables
  of the field sweep, Sinosphere readings, per-language listed words, and the LexiliAsel
  precedent models learned from them (tagged JSON).

Reader: `word_selection/backend.py` and `word_selection/shard_store.py` in
https://github.com/Palaeos/GlobasaLexiTools.

## Licence

Wiktionary content is CC BY-SA 4.0 (and GFDL); this derived data is shared under CC BY-SA 4.0.
The Globasa word list and documentation are CC0 (Globasa Team). No GPL data is included
(KaamelDict is not shipped), and no Camel Morph data.
