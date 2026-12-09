"""Interim render of a letter set (user 2026-12-09: the user wants to see the interim scripts; Latin scaled to equal
legibility for a density comparison; a key for every set).

  python interim_render.py TAG STAGE "settings" "sac .95 / .99" "note" [BASE_TAG]

Writes out/interim/NN_<stage>.png (sample: the set's headline render with Latin at the equally legible size and the ink
area per 100 words under each column, stacked over the BASE_TAG set (default _gf) rendered the same way), NN_<stage>_key.png,
latest.png, latest_key.png, and one line in INDEX.md. Not committed (images).

Equal legibility: out/saccade_info_leg{TAG}.json (saccade_info.py SECTIONS=latin,derivative LADDER=8,9,10,11,12,13,14,16
N_FIX=300 INFO_MODE=word TAG=_leg{TAG}) gives the reader's P(fixated word read right) per size; the script's size with the
same value as Latin at 16 px/em (script_sizes.json: Latin's comfortable size) is interpolated; Latin is drawn at
PPEM x (16 / script size). (The 95%-of-plateau size of saccade_info.plateau was tried and rejected: Latin's ladder ends at
12 px/em, where its letters per fixation are still rising.) Without that file:
(fallback: equal-height scaling, legibility ratio unavailable): the script's letter height is Latin's ascender height
(.78 em), so the same px/em.
"""
import json
import os
import shutil
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
D = os.path.join(OUT, "interim")
PPEM = float(os.environ.get("PPEM", 22))


def ratio(tag):
    """(Latin px/em, script px/em, label) of the equal-legibility size, or (None, None, fallback label)."""
    p = os.path.join(OUT, f"saccade_info_leg{tag}.json")
    if not os.path.exists(p):
        return None, None, "(fallback: equal-height scaling, legibility ratio unavailable)"
    r = json.load(open(p, encoding="utf8"))

    lat = 16.0                                   # Latin's smallest comfortable size (script_sizes.json anchor)
    lrows = sorted(r["latin"], key=lambda x: x["px_per_em"])
    target = min(lrows, key=lambda x: abs(x["px_per_em"] - lat))["fixated_right"]   # P(fixated word read right) there
    drows = sorted((x for x in r["derivative"] if x.get("chosen")), key=lambda x: x["px_per_em"])
    der = next((drows[i]["px_per_em"] + (target - drows[i]["fixated_right"]) / (drows[i + 1]["fixated_right"]
                - drows[i]["fixated_right"]) * (drows[i + 1]["px_per_em"] - drows[i]["px_per_em"])
                for i in range(len(drows) - 1) if drows[i]["fixated_right"] <= target <= drows[i + 1]["fixated_right"]), None)
    if der is None:
        return None, None, "(fallback: equal-height scaling, legibility ratio unavailable: target misread rate not bracketed)"
    return lat, der, (f"equal legibility: script {der:.1f} px/em reads the fixated word as often (P {target:.2f}) as "
                      f"Latin at {lat:g} px/em")


def render(tag, key=None, stage=None):
    ca = os.path.join(OUT, f"code_assign{tag}.json")
    env = dict(os.environ, QAP_TAG=tag, CODE_ASSIGN=ca, CODE_ROW="0",
               MED_MARKERS=os.environ.get("INTERIM_MED", os.path.join(OUT, "block_code_gf.json")), MED_GAP=".2",
               CODA_CODE=os.path.join(OUT, f"coda_code{tag}.json"), OUT_TAG="_interim",
               INNER_CORNERS="1" if tag == "_gf" else "0", OMP_NUM_THREADS="1", RAYON_NUM_THREADS="1")
    lat, der, label = ratio(tag)
    if lat:
        env["LATIN_PPEM"] = str(PPEM * lat / der)
    env["LATIN_NOTE"] = label
    env.setdefault("ONLY_LAST", "1")
    env.setdefault("N_SLOT", "dot")               # user 2026-12-09: -n = a dot in the coda position, medial stacked above
    if key:
        env.update(KEY_OUT=key, KEY_STAGE=stage or tag)
    subprocess.run(["nice", "-n", "19", sys.executable, os.path.join(HERE, "headline_render.py")], env=env, check=True,
                   stdout=subprocess.DEVNULL, cwd=HERE)
    return os.path.join(OUT, "fonts", f"headline{tag}_interim.png"), label


def main():
    tag, stage, settings, sac, note = sys.argv[1:6]
    base = sys.argv[6] if len(sys.argv) > 6 else "_gf"
    os.makedirs(D, exist_ok=True)
    nn = 1 + max([int(f[:2]) for f in os.listdir(D) if f[:2].isdigit()] or [0])
    key_path = os.path.join(D, f"{nn:02d}_{stage}_key.png")
    a_p, lab_a = render(tag, key_path, stage)
    b_p, lab_b = render(base)
    a, b = Image.open(a_p).convert("RGB"), Image.open(b_p).convert("RGB")
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
    out = Image.new("RGB", (max(a.width, b.width), a.height + b.height + 86), "white")
    d = ImageDraw.Draw(out)
    d.text((8, 4), f"NEW: {stage} ({settings}; {sac} saccades/100 words)", fill="black", font=f)
    d.text((8, 28), lab_a, fill="black", font=f)
    out.paste(a, (0, 54))
    d.text((8, a.height + 58), f"BASE: {base} ({lab_b})", fill="black", font=f)
    out.paste(b, (0, a.height + 86))
    p = os.path.join(D, f"{nn:02d}_{stage}.png")
    out.save(p)
    shutil.copy(p, os.path.join(D, "latest.png"))
    shutil.copy(key_path, os.path.join(D, "latest_key.png"))
    with open(os.path.join(D, "INDEX.md"), "a", encoding="utf8") as fh:
        if fh.tell() == 0:
            fh.write("| time | image (key) | stage | settings | saccades/100 words (.95 / .99) | note |\n|---|---|---|---|---|---|\n")
        fh.write(f"| {time.strftime('%Y-%m-%d %H:%M')} | {os.path.basename(p)} ({os.path.basename(key_path)}) | {stage} | "
                 f"{settings} | {sac} | {note}; Latin scale: {lab_a} |\n")
    print(p, key_path)


main()
