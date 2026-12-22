#!/bin/bash
# dec_table.sh MODE [SIZES]: the decode-at-context table through the serve path (the launcher's settings: ctx 131072, chunk 4096, greedy, 128 tokens, 3 requests, each extending the previous prompt with the
# generated tokens).  MODE: mtp (--mtp FILE --spec mtp --spec-adaptive) or plain.  SIZES default "4000 16000 32000 130000" (prompt tokens, ~/sumoserve-mac/ling32/dec/ids_N.txt).  Run through l32run.sh.
S=$HOME/sumoserve-mac/ling32
B=$S/bin/ling32-metal
M=$S/models/Ling-3.2-Air-SQ-96.sumoserve
MT=$S/models/Ling-3.2-Air-MTP.sumoserve
MODE=$1
SIZES=${2:-"4000 16000 32000 130000"}
for n in $SIZES; do
  echo "== $MODE decode, prompt $n tokens, ctx 131072, chunk 4096, greedy, 128 tokens"
  if [ "$MODE" = mtp ]; then
    python3 -I $S/serve_decode_v2.py $B $S/dec/ids_$n.txt 3 128 --model $M --ctx 131072 --chunk 4096 --mtp $MT --spec mtp --spec-adaptive 2>&1
  else
    python3 -I $S/serve_decode_v2.py $B $S/dec/ids_$n.txt 3 128 --model $M --ctx 131072 --chunk 4096 2>&1
  fi
done
