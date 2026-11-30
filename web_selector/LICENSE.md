# Web Word Selector: licences and sources

The page, its worker and the Word Selector code (`word_selection/`, `py.zip`) are the
GlobasaLexiTools repository's, under the MIT licence
(https://github.com/Palaeos/GlobasaLexiTools).

## Software shipped in this folder

| Component | Licence | Source |
|---|---|---|
| Pyodide core (`pyodide/`) | MPL-2.0 | https://github.com/pyodide/pyodide |
| numpy, pandas, python-dateutil, pytz, six, tzdata (`wheels/`, Pyodide builds) | BSD-3 / BSD-3 / Apache-2.0 + BSD-3 / MIT / MIT / Apache-2.0 | the Pyodide release, unmodified |
| msgpack, requests, urllib3, idna, charset_normalizer, certifi, pyodide_http (`wheels/`) | Apache-2.0 / Apache-2.0 / MIT / BSD-3 / MIT / MPL-2.0 / MIT | the Pyodide release, unmodified |
| pypinyin (`wheels/`) | MIT | https://pypi.org/project/pypinyin/ |
| korean_romanizer (`wheels/`) | GPL-3.0 | https://pypi.org/project/korean-romanizer/ (the wheel holds the full source) |
| transliterate (`wheels/`) | GPL-2.0 / LGPL-2.1 | https://pypi.org/project/transliterate/ (the wheel holds the full source) |
| MeCab 0.996 (`wasm/mecab.*`) | BSD / LGPL / GPL (any one), see `wasm/MECAB-BSD.txt` | built by web/build_wasm.sh from https://github.com/taku910/mecab |

The two GPL wheels are distributed unmodified, as published on PyPI, with their source inside
them; they are used for romanizing Korean and Russian when Wiktionary gives no romanization.

## Data (fetched from the Hugging Face dataset pinned in `shards.json`)

| Data | Licence | Source |
|---|---|---|
| Wiktionary translation tables, entries, senses (English, German, French, Spanish, Japanese, Chinese editions), plurals, pronunciations, Sinosphere readings | CC BY-SA 4.0 (and GFDL) | Wiktionary via wiktextract dumps (kaikki.org) |
| Globasa word list, methodology, Q&A, grammar page | CC0 (Globasa Team) | https://cdn.globasa.net/api2/word-list.csv, Globasa-Team/main-pages-grav, Globasa-Team/xwexi-pages-grav |
| Doxo passages (dossier usage examples) | as the Globasa tools site: copyrighted works left out | Globasa-Team/doxo-pages-grav and the repository's TMX |
| MeCab IPAdic (Japanese readings) | IPAdic licence (see its COPYING) | the translator's pin in `models.json` |

Not shipped: KaamelDict (GPL; the local Word Selector reads it from a cache, never
committed) and the Camel Morph MSA database (not in v1). The pages label the paths that
fall back without them.
