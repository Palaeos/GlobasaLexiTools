#!/bin/bash
# tier 1 onset search (as the 2026-12-10 runs). usage: search_t1.sh TAG [VAR=val ...]
cd "$(dirname "$(readlink -f "$0")")/.."
O=$PWD/out
TAG=$1; shift
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=2 PYTHONHASHSEED=0 INNER_CORNERS=0
env FRAME=quads FEATURE_CODE=$O/feature_code_quad_t1.json BIT_METRIC=reader BAR_N=1 N_THIN_W=.2 CX_TOP=11 MIN_BITS=1.5 SHAPE_MIN=1.5 LAMBDAS=1 SEQ_W=1e-3 WIDTH_W=.01 PEN_W=.01 JUNC_W=.01 INK_W=.01 X_W=.03 W_MODE=coplaus CX_COST=packing BLOCK_CROWD=1 CODA_CODE=$O/coda_code_pn1.json NULL_RING=1 START_FROM=$O/code_assign_pn2_sharp_quads.json TAG=$TAG "$@" nice -n 19 ../venv/bin/python code_assign.py
