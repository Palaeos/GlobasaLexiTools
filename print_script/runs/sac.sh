#!/bin/bash
# usage: sac.sh <qap_tag> <out_tag> [seeds]   (bar -n baseline setup, rust engine)
cd "$(dirname "$(readlink -f "$0")")/.."
export RAYON_NUM_THREADS=${TH:-4} OMP_NUM_THREADS=${TH:-4} OPENBLAS_NUM_THREADS=${TH:-4} MKL_NUM_THREADS=${TH:-4}
LADDER=${LADDER:-13} N_FIX=300 SECTIONS=saccades INFO_MODE=word SAC_TOP=1 SAC_SEEDS=${3:-2} SAC_CRITS=${SAC_CRITS:-.95,.99} SAC_LATIN=0 HAND_SIGNS=1 \
HS_SIGNS='{"i":"dot-R","e":"tick-R","o":"dot-L","u":"tick-L"}' V_DOT_R=.14 SIDE_MEDIALS=1 ONLY_SIDE=1 STACK=1 \
MED_MARKERS=$PWD/out/block_code_pn3.json N_CODA=1 N_SHAPE=stem N_THIN_W=.2 QAP_TAG=$1 TAG=$2 \
nice -n 19 ../venv/bin/python saccade_info.py
