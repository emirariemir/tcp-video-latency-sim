#!/usr/bin/env bash
set -euo pipefail

LAT_LIST=(0 50 100 200 300 500)
SIM_TIME=30

mkdir -p results

for L in "${LAT_LIST[@]}"; do
  OUT="results/flowmon_latency_${L}ms.xml"
  echo ">> Running extraLatencyMs=${L} ..."
  ./ns3 run "scratch/latency_tcp_video.cc --simTime=${SIM_TIME} --extraLatencyMs=${L} --flowmonOut=${OUT}"
done

echo "Done. XML files in results/"