#!/usr/bin/env bash
K=("$1" --kubeconfig "$2")
while :; do
  ts=$(date -u +%s.%N)
  r=$("${K[@]}" -n lab get deploy masa-consumer -o jsonpath='{.spec.replicas},{.status.readyReplicas}' 2>/dev/null) && echo "R,$ts,$r"
  "${K[@]}" -n lab get pods -l app=masa-consumer -o jsonpath='{range .items[*]}{.metadata.name},{.spec.nodeName},{.status.phase},{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' 2>/dev/null | sed "s/^/P,$ts,/"
  "${K[@]}" -n lab top pods -l app=masa-consumer --no-headers 2>/dev/null | awk -v t="$ts" '{print "U,"t","$1","$2","$3}'
  "${K[@]}" top nodes --no-headers 2>/dev/null | awk -v t="$ts" '{print "N,"t","$1","$2","$4}'
  sleep 3
done
