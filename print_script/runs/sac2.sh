#!/bin/bash
# saccade score / sheet with the 2026-12-28 signs: vowels by kind and number (i dot, o two dots, u tick, e round cup; user: "double vs a
# single dot, not position"), clean medials. usage: [VAR=val] sac2.sh <qap_tag> <out_tag> [seeds]; SIGNS / MEDW / MEDH / ROW override
cd "$(dirname "$(readlink -f "$0")")/.."
export RAYON_NUM_THREADS=${TH:-4} OMP_NUM_THREADS=${TH:-4} OPENBLAS_NUM_THREADS=${TH:-4} MKL_NUM_THREADS=${TH:-4}
D='{"i":"dot-C","o":"dot-LR","u":"tick-C","e":"cupbig"}'
if [ "${MED:-clean}" = clean ]; then export SIDE_MED_SET=clean SIDE_MED_W=${MEDW:-.5} SIDE_MED_H=${MEDH:-.36}; else export MED_MARKERS=$PWD/out/block_code_pn3.json; fi
[ "${ROW:-.62}" = 0 ] || export HS_ROW_W=${ROW:-.62}
LADDER=${LADDER:-11,9} N_FIX=300 SECTIONS=saccades INFO_MODE=word SAC_TOP=1 SAC_SEEDS=${3:-2} SAC_CRITS=${SAC_CRITS:-.95,.99} SAC_LATIN=0 HAND_SIGNS=1 \
HS_SIGNS=${SIGNS:-$D} V_DOT_R=${DOT:-.14} V_DOT2_R=${DOT2:-.09} SIDE_MEDIALS=1 ONLY_SIDE=1 STACK=1 SLOT_GAP=${SLOT_GAP:-.2} STEM_KERN=${STEM_KERN:-.12} SLOT_CLEAR=${SLOT_CLEAR:-.14} STACK_MED_H=${STACK_MED_H:-.32} SLOT_SEP=${SLOT_SEP:-.24} N_CODA=1 N_SHAPE=stem N_THIN_W=.2 \
QAP_TAG=$1 TAG=$2 nice -n 19 ../venv/bin/python saccade_info.py
