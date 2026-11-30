"""Word Selector -- local page for automated Globasa word selection.

    venv/bin/python "Word Selector.py"        then open http://localhost:8092

On a fresh clone, ./setup.sh --selector first builds the Wiktionary concept
index (WiktionaryLMDB_concepts/) and the tables it reads (about an hour).

Build a concept from Wiktionary senses (any built wiki), Wikipedia articles /
Wikidata QIDs and seed words; the page gathers the source words, renders them
in Globasa letters, clusters etymons, ranks clusters by the methodology,
proposes blended roots and assembles a decision dossier. Nothing is written to
the word list: Save appends to word_selection_decisions.jsonl (and the dossier
to word_selection_dossiers/), and hand-edited renderings to
word_selection_overrides.jsonl, which word_selection_eval.py can use as gold.
"""

import datetime
import json
import os
import re
import sys

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
# the routes are thin wrappers: word_selection/api.py holds them (the web Word Selector
# in web_selector/ calls the same functions)
from word_selection import api, concept_index, field

DECISIONS = os.path.join(ROOT, "word_selection_decisions.jsonl")
OVERRIDES = os.path.join(ROOT, "word_selection_overrides.jsonl")
DOSSIERS = os.path.join(ROOT, "word_selection_dossiers")
REDDIT = os.path.join(ROOT, "word_selection_reddit")
PORT = int(os.environ.get("WS_PORT", 8092))

app = Flask(__name__)

NO_INDEX = ("The Wiktionary concept index (WiktionaryLMDB_concepts/) is not built: "
            "run ./setup.sh --selector (about an hour), then restart.")
# Everything that reads the concept index; the page shows the error instead of empty results.
NEEDS_INDEX = {"/api/run", "/api/reddit", "/api/senses", "/api/entry", "/api/expand", "/api/contrasts",
               "/api/dossier", "/api/check"}


@app.before_request
def require_index():
    if request.path in NEEDS_INDEX and not concept_index.available():
        return jsonify({"error": NO_INDEX}), 503


@app.errorhandler(Exception)
def api_error(e):
    """A failing API call answers in JSON, which the page shows, rather than an HTML 500."""
    if isinstance(e, HTTPException):
        return e
    if isinstance(e, api.ApiError):
        return jsonify({"error": e.message}), e.status
    app.logger.exception(e)
    return jsonify({"error": f"{type(e).__name__}: {e}"}), 500


def _saved_overrides():
    out = {}
    if os.path.exists(OVERRIDES):
        with open(OVERRIDES, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    out[f"{r['lang']}\t{r['word']}"] = r["form"]
                except (ValueError, KeyError):
                    pass
    return out


def _overrides():
    return {**_saved_overrides(), **request.json.get("overrides", {})}


@app.route("/")
def index():
    return send_from_directory(ROOT, "word_selector.html")


@app.route("/fonts/<path:filename>")
def fonts(filename):
    return send_from_directory(os.path.expanduser("~/.local/share/fonts"), filename)


@app.route("/api/langs")
def langs():
    return jsonify(api.langs())


@app.route("/api/senses")
def senses():
    """Translation-table senses of a headword in any built edition (wiki=en default)."""
    return jsonify(api.senses(request.args.get("word", ""), request.args.get("wiki", "en")))


@app.route("/api/editions")
def editions():
    return jsonify(api.editions())


@app.route("/api/expand", methods=["POST"])
def expand():
    return jsonify(api.expand(request.json.get("seeds", "")))


@app.route("/api/field", methods=["POST"])
def field_sweep():
    """Semantic-field sweep in native editions' own glosses (no English pivot)."""
    r = request.json or {}
    return jsonify(api.field_sweep(r.get("terms", ""), r.get("spread", True)))


@app.route("/api/field/status")
def field_status():
    return jsonify(api.field_status())


@app.route("/api/article")
def article():
    return jsonify(api.article(request.args.get("lang", "en"), request.args.get("title", "")))


@app.route("/api/wdsearch")
def wdsearch():
    return jsonify(api.wdsearch(request.args.get("q", ""), request.args.get("lang", "en")))


@app.route("/api/run", methods=["POST"])
def run():
    return jsonify(api.run(request.json["concept"], _overrides()))


@app.route("/api/entry")
def entry():
    """A source word's own-language Wiktionary senses, to investigate its meaning."""
    return jsonify(api.entry(request.args.get("lang", ""), request.args.get("word", "")))


@app.route("/api/progress")
def progress():
    """The running pipeline's current stage, for the page to show while it waits."""
    return jsonify(api.progress())


@app.route("/api/methodology")
def methodology_passages():
    """Every passage of the methodology, Q&A and grammar phonotactics, for the reader."""
    return jsonify(api.methodology_passages())


@app.route("/api/contrasts", methods=["POST"])
def find_contrasts():
    """Auto-pivot sweep: contrasts the source languages make inside this concept."""
    return jsonify(api.find_contrasts(request.json["concept"], _overrides()))


@app.route("/api/dossier", methods=["POST"])
def make_dossier():
    r = request.json
    return jsonify(api.make_dossier(r["concept"], _overrides(), r.get("cluster", 0), r.get("form")))


@app.route("/api/reddit", methods=["POST"])
def reddit_post():
    """The current result as a Reddit post (Markdown), saved to word_selection_reddit/."""
    r = request.json
    concept = r["concept"]
    md = api.reddit_markdown(concept, _overrides(), r.get("form"), r.get("max", 6))
    os.makedirs(REDDIT, exist_ok=True)
    label = re.sub(r"[^\w-]+", "_", concept.get("label") or "concept").strip("_") or "concept"
    path = os.path.join(REDDIT, f"{label}_{datetime.date.today().isoformat()}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)
    return jsonify({"markdown": md, "path": os.path.relpath(path, ROOT), "chars": len(md)})


@app.route("/api/check", methods=["POST"])
def check():
    """Evaluate a form the user typed: collisions + closeness to a cluster's sources."""
    r = request.json
    concept = r.get("concept")
    return jsonify(api.check(r["form"], concept, _overrides() if concept else {}, r.get("cluster", 0)))


@app.route("/api/override", methods=["POST"])
def override():
    r = request.json
    with open(OVERRIDES, "a", encoding="utf-8") as f:
        f.write(json.dumps({"lang": r["lang"], "word": r["word"], "form": r["form"],
                            "when": datetime.datetime.now().isoformat(timespec="seconds")},
                           ensure_ascii=False) + "\n")
    return jsonify({"ok": True})


@app.route("/api/save", methods=["POST"])
def save():
    r = request.json
    when = datetime.datetime.now().isoformat(timespec="seconds")
    os.makedirs(DOSSIERS, exist_ok=True)
    md_path = os.path.join(DOSSIERS, f"{r['form']}_{when[:10]}.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(r.get("markdown", ""))
    rec = {"when": when, "form": r["form"], "concept": r["concept"], "cluster": r.get("cluster", 0),
           "lexiliasel": r.get("lexiliasel", ""), "note": r.get("note", ""),
           "dossier": os.path.relpath(md_path, ROOT)}
    with open(DECISIONS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return jsonify({"ok": True, "dossier": rec["dossier"]})


if not concept_index.available():
    print("Warning: " + NO_INDEX)
import threading
def _warm():
    from word_selection import precedent
    field.warm()          # gloss caches, built once
    precedent.warm()      # LexiliAsel precedent models, kept on disk until the inputs change


threading.Thread(target=_warm, daemon=True).start()
print(f"Word Selector on http://localhost:{PORT}")
app.run(port=PORT, debug=False)
