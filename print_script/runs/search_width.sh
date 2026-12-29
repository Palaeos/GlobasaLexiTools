#!/bin/bash
# onset search from y1g2 with a stronger price on the drawn width of common letters (user, 2026-12-28: "Have the search make common letters
# narrower"); all other settings = the search behind y1g2 (h20: AES_W .03, ANC_W .2). usage: search_width.sh WIDTH_W TAG [VAR=val ...]
cd "$(dirname "$(readlink -f "$0")")/.."
O=$PWD/out; W=$1; T=$2; shift 2
exec runs/search_t1.sh $T CX_MODE=price CX_TOP=6 LAMBDAS=20 RAYON_NUM_THREADS=1 FAQ_STARTS=2 CAP_STARTS=2 START_FROM=$O/code_assign_y1g2.json \
  MIS_LK=/media/paleos/Warehouse2/Language/Claude/quad_hard_t1.npy MIS_SCALE=4.2 SEARCH_SEED=37 AES_W=.03 ANC_W=.2 ANC_WRONG=${ANC_WRONG:-.3} WIDTH_W=$W \
  "MIS_FROM=$O/doubt/p05_*.npz;$O/doubt/d13_*.npz;$O/doubt/d27_*.npz" "MIS_SET=$O/code_assign_p05.json;$O/code_assign_d13.json;$O/code_assign_d27.json" "$@"
