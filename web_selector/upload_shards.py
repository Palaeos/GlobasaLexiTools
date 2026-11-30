# Upload the web Word Selector's data (web_selector/build_shards.py output) to a Hugging Face
# dataset repo and pin the commit in web_selector/shards.json.
# Tier: script. Run it from your own shell (the Claude sandbox crawls through its proxy; xet
# transfers stalled there, plain LFS works):
#
#   HF_HUB_DISABLE_XET=1 venv/bin/python web_selector/upload_shards.py            dry run: what would go up
#   HF_HUB_DISABLE_XET=1 venv/bin/python web_selector/upload_shards.py --upload   upload (resumable), pin
#   venv/bin/python web_selector/upload_shards.py --pin                           pin the repo's current head
#
# The dataset card (web_selector/dataset_card.md) is copied into the folder as README.md first.
# upload_large_folder() is resumable: rerun the same command after an interruption. The token
# comes from huggingface_hub's login store (`hf auth login`); this script never reads it.
# After pinning: web_selector/build.sh, then web_selector/deploy.sh.

import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PINS = os.path.join(HERE, "shards.json")
CARD = os.path.join(HERE, "dataset_card.md")
SHARDS = os.environ.get("WS_SHARDS", "/media/paleos/Warehouse2/Language/Claude/word_selector_shards")
SKIP = set()

with open(PINS, encoding="utf-8") as f:
    pins = json.load(f)
repo = pins["shards"]["repo"]
with open(os.path.join(SHARDS, "manifest.json"), encoding="utf-8") as f:
    manifest = json.load(f)

files = total = 0
for base, dirs, names in os.walk(SHARDS):
    for n in names:
        if n not in SKIP and not n.endswith(".tmp"):
            files += 1
            total += os.path.getsize(os.path.join(base, n))
print(f"{SHARDS} -> https://huggingface.co/datasets/{repo}")
print(f"  {files} files, {total / 1e6:.0f} MB; manifest built {manifest.get('built')}")
print(f"  families: {len(manifest['families'])}, whole files: {len(manifest.get('files', {}))}")


def pin(api):
    revision = api.dataset_info(repo).sha
    remote = {p.path: p.size for p in api.get_paths_info(repo, ["manifest.json", "files/word-list.csv.gz"],
                                                         repo_type="dataset", revision=revision)}
    for name in ("manifest.json", "files/word-list.csv.gz"):
        if remote.get(name) != os.path.getsize(os.path.join(SHARDS, name)):
            sys.exit(f"{repo}@{revision}: {name} missing or a different size (shards.json not changed)")
    pins["shards"]["revision"] = revision
    with open(PINS, "w", encoding="utf-8") as f:
        json.dump(pins, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"pinned {repo}@{revision} in web_selector/shards.json; now web_selector/build.sh")


if "--upload" not in sys.argv and "--pin" not in sys.argv:
    print("\ndry run: --upload uploads (HF_HUB_DISABLE_XET=1, from your own shell) and pins; --pin pins only")
    sys.exit(0)

from huggingface_hub import HfApi

api = HfApi()
print(f"logged in as {api.whoami()['name']}")      # fails here, before any upload, when not logged in
if "--upload" in sys.argv:
    if os.environ.get("HF_HUB_DISABLE_XET") != "1":
        print("note: HF_HUB_DISABLE_XET=1 is recommended (xet uploads stalled before, 2026-11-28)")
    shutil.copyfile(CARD, os.path.join(SHARDS, "README.md"))
    api.create_repo(repo, repo_type="dataset", private=False, exist_ok=True)
    api.upload_large_folder(repo_id=repo, folder_path=SHARDS, repo_type="dataset",
                            ignore_patterns=["*.tmp", ".cache/**"], num_workers=4)
pin(api)
