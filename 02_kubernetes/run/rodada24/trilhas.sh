#!/usr/bin/env bash
# Rodada 24 (tsc_kubernetes): base da rodada 23 com espera de rollout limitada a 80 s no envoltorio
# (na rodada 23 a espera de ate 180 s excedia o limite de 120 s do 'kubectl scale' do executor) - trilhas experimentais independentes, executadas DENTRO do tsc-sandbox.
# Automacao: Douglas Santos Louro (Douglasdsl). Uso: trilhas.sh ferramentas|limpar|T1..T5
# Cada trilha recria o cluster kind do zero e grava OK|PARCIAL|FALHA|INVALIDO em /workspace/exec/<T>.resultado
set -uo pipefail
W=/workspace/exec; F=/workspace/dados/fasta; TL=/workspace/tools; GB=$TL/bin
BRANCH=experimento/execucao-sandbox; KIND_V=v0.27.0; KUBECTL_V=v1.32.2; HELM_V=v3.17.0
T=${1:?uso}; SEMENTE=23; FALHAS=0; REPS=5; FARGS=(); ROT=""; D=$W/$T; KCFG=""
FL=(--fasta-a "$F/low_NC_001802.1.fasta" --fasta-b "$F/low_NC_001722.1.fasta")
FM=(--fasta-a "$F/medium_NC_045512.2.fasta" --fasta-b "$F/medium_MN996532.2.fasta")
FB=(--fasta-a "$F/bact_NC_000913.3_1-40000.fasta" --fasta-b "$F/bact_NC_003197.2_1-40000.fasta")
exec >>"$W/execucao.log" 2>&1 </dev/null
etapa(){ echo "=== $(date -u +%FT%TZ) [$T] $* ==="; }
kc(){ "$GB/kubectl" --kubeconfig "$KCFG" "$@"; }
fim(){ rm -f "$D/hook.sh"; echo "$1" >"$W/$T.resultado"; echo "TRILHA_FIM [$T] resultado=$1 falhas=$FALHAS"; exit 0; }

ferramentas(){
  mkdir -p "$GB"; get(){ [ -s "$2" ] || curl -fsSL --retry 3 --max-time 600 -o "$2" "$1"; }
  local K=https://github.com/kubernetes-sigs/kind/releases/download/$KIND_V/kind-linux-amd64
  local C=https://dl.k8s.io/release/$KUBECTL_V/bin/linux/amd64/kubectl
  local H=https://get.helm.sh/helm-$HELM_V-linux-amd64.tar.gz
  get "$K" "$TL/kind-$KIND_V" && get "$K.sha256sum" "$TL/kind.sha" &&
  echo "$(awk '{print $1}' "$TL/kind.sha")  $TL/kind-$KIND_V" | sha256sum -c - &&
  get "$C" "$TL/kubectl-$KUBECTL_V" && get "$C.sha256" "$TL/kubectl.sha" &&
  echo "$(cat "$TL/kubectl.sha")  $TL/kubectl-$KUBECTL_V" | sha256sum -c - &&
  get "$H" "$TL/helm-$HELM_V.tgz" && get "$H.sha256sum" "$TL/helm.sha" &&
  echo "$(awk '{print $1}' "$TL/helm.sha")  $TL/helm-$HELM_V.tgz" | sha256sum -c - &&
  tar -xzf "$TL/helm-$HELM_V.tgz" -C "$TL" linux-amd64/helm &&
  install -m 755 "$TL/kind-$KIND_V" "$GB/kind" && install -m 755 "$TL/kubectl-$KUBECTL_V" "$GB/kubectl" &&
  install -m 755 "$TL/linux-amd64/helm" "$GB/helm"
}
limpar(){
  pkill -f 'amostrar.s[h]' 2>/dev/null
  for c in $("$GB/kind" get clusters 2>/dev/null); do "$GB/kind" delete cluster --name "$c" >/dev/null 2>&1; done
  local ids; ids=$(docker ps -aq); [ -z "$ids" ] || docker rm -f $ids >/dev/null 2>&1
  docker network prune -f >/dev/null 2>&1; true
}
metrics(){
  local i SP TP CP
  for i in $(seq 1 18); do kc top nodes >/dev/null 2>&1 && { echo "METRICS [$T]: disponivel"; return 0; }; sleep 10; done
  SP=$(kc -n kube-system get deploy metrics-server -o jsonpath='{.spec.template.spec.containers[0].args}' | grep -oE 'secure-port=[0-9]+' | cut -d= -f2)
  TP=$(kc -n kube-system get svc metrics-server -o jsonpath='{.spec.ports[0].targetPort}')
  CP=$(kc -n kube-system get deploy metrics-server -o jsonpath='{.spec.template.spec.containers[0].ports[0].containerPort}')
  echo "EVIDENCIA [$T] metrics-server targetPort=$TP containerPort=${CP:-nenhum} secure-port=${SP:-nenhum}"
  if [ -n "$SP" ] && [ -z "$CP" ] && [ "$TP" != "$SP" ]; then
    kc -n kube-system patch svc metrics-server --type=json -p '[{"op":"replace","path":"/spec/ports/0/targetPort","value":'"$SP"'}]' || return 1
  fi
  for i in $(seq 1 30); do kc top nodes >/dev/null 2>&1 && { echo "METRICS [$T]: disponivel_apos_correcao"; return 0; }; sleep 10; done
  echo "METRICS [$T]: indisponivel"; return 1
}
storage(){
  local t PN CN
  no_de(){ kc -n "$1" get pods -o json | jq -r --arg p "$2" '.items[]|select(.metadata.deletionTimestamp==null and .status.phase=="Running" and (.metadata.name|startswith($p)))|.spec.nodeName' | sort -u | paste -sd, -; }
  for t in $(seq 1 10); do
    PN=$(no_de tsc-masa masa-producer); CN=$(no_de lab masa-consumer)
    echo "STORAGE [$T] tentativa=$t producer=$PN consumer=$CN"
    if [ -n "$PN" ] && [ -n "$CN" ] && [[ "$PN" != *,* ]] && [[ ",$CN," != *",$PN,"* ]]; then break; fi
    [ "$t" -lt 10 ] || return 1
    kc -n tsc-masa rollout restart deploy/masa-producer && kc -n tsc-masa rollout status deploy/masa-producer --timeout=300s || return 1
    sleep 15
  done
  timeout 600 python3 02_kubernetes/test_storage.py
}
subir(){
  D=$W/$T; P=$D/projeto; rm -rf "$D"; mkdir -p "$D"
  git clone -q -b "$BRANCH" "$W/projeto.bundle" "$P" && cd "$P" || return 1
  cp 01_aplicacoes/.env.example 01_aplicacoes/.env; mkdir -p 02_kubernetes/bin
  cp "$GB/kind" "$GB/helm" 02_kubernetes/bin/; KCFG=$P/02_kubernetes/kubeconfig
  cat >02_kubernetes/bin/kubectl <<WR
#!/usr/bin/env bash
# Envoltorio da rodada 23: executa o kubectl real e reaplica o cenario (hook.sh) apos comandos que alteram objetos.
"$GB/kubectl" "\$@"; rc=\$?
if [ -z "\${EM_HOOK:-}" ] && [ -s "$D/hook.sh" ] && printf ' %s ' "\$@" | grep -qE ' (apply|replace|create|patch|scale|set|rollout) '; then
  EM_HOOK=1 bash "$D/hook.sh" >>"$D/hook.log" 2>&1
fi
exit \$rc
WR
  chmod 755 02_kubernetes/bin/kubectl; export PATH="$P/02_kubernetes/bin:$PATH"
  limpar
  etapa build; timeout 3600 docker compose -p 01_projeto -f 01_aplicacoes/compose.yaml build >"$D/build.log" 2>&1 || { tail -40 "$D/build.log"; return 1; }
  etapa cluster; timeout 1800 bash 02_kubernetes/create-cluster.sh || return 1
  [ -f "$KCFG" ] || { KCFG=$D/kubeconfig; "$GB/kind" get kubeconfig --name tsc-local >"$KCFG" || return 1; }
  export KUBECONFIG=$KCFG
  etapa setup; timeout 2700 bash 02_kubernetes/setup.sh >"$D/setup.log" 2>&1 || { tail -60 "$D/setup.log"; return 1; }
  etapa metrics; metrics || return 1
  etapa storage; storage || return 1
}
ordem(){ python3 -c 'import random,sys
s,r=sys.argv[1],int(sys.argv[2]); e=sys.argv[3:]
l=[(x,i) for x in e for i in range(1,r+1)]; random.Random(s).shuffle(l)
print("\n".join(f"{x} {i}" for x,i in l))' "$@"; }
diag_falha(){ # evidencia da falha: pods, replicas, eventos e cenario aplicado
  echo "DIAG [$T] pods:"; kc -n lab get pods -o wide 2>&1 | sed 's/^/DIAG   /'
  echo "DIAG [$T] replicas(spec ready updated): $(kc -n lab get deploy masa-consumer -o jsonpath='{.spec.replicas} {.status.readyReplicas} {.status.updatedReplicas}' 2>&1)"
  kc -n lab get events --sort-by=.lastTimestamp 2>&1 | tail -25 | sed 's/^/DIAG   evento: /'
  tail -15 "$D/hook.log" 2>/dev/null | sed 's/^/DIAG   hook: /'
}
rodar(){
  local cen=$1 est=$2 pf=$3 aq=$4 a=() rc=0 antes novo sp rot; shift 4
  local PFR=${ROT:-$pf}
  case $est in greedy) a=(--scheduler kse);; refine) a=(--scheduler kse --policy RefineLB);; keda) a=(--scheduler keda);; esac
  antes=$(ls 04_resultado/runs | sort)
  bash "$W/amostrar.sh" "$GB/kubectl" "$KCFG" >"$D/amostra.tmp" 2>/dev/null </dev/null & sp=$!
  timeout 3600 bash "02_kubernetes/run/$pf.sh" "${a[@]}" "$@" </dev/null || rc=$?
  kill "$sp" 2>/dev/null; wait "$sp" 2>/dev/null
  novo=$(comm -13 <(printf '%s\n' "$antes") <(ls 04_resultado/runs | sort) | head -1)
  rot="rep=$cen/$est"; [ "$aq" = aq ] && rot="aquecimento=$cen/$est"
  if [ "$rc" -ne 0 ] || [ -z "$novo" ]; then echo "ERRO $rot trilha=$T pf=$PFR rc=$rc"; diag_falha; return 1; fi
  mv "$D/amostra.tmp" "04_resultado/runs/$novo/amostras.csv"
  printf '{"trilha":"%s","cenario":"%s","estrategia":"%s","perfil":"%s","aquecimento":%s}\n' \
    "$T" "$cen" "$est" "$PFR" "$([ "$aq" = aq ] && echo true || echo false)" >"04_resultado/runs/$novo/cenario.json"
  ULTIMO=$novo
  if [ "$aq" = aq ]; then echo "$novo" >>"$D/aquecimento.txt"; else echo "$novo $cen $est $PFR" >>"$D/runs.txt"; fi
  echo "OK $rot trilha=$T pf=$PFR id=$novo"
}
validar(){ TR=$T python3 "$W/validar.py" "04_resultado/runs/$ULTIMO" "$@"; }
bloco(){ # cenario perfil "estrategias" verificacoes... ; retorna 3 se invalido
  local cen=$1 pf=$2 ests=$3 e item; shift 3
  for e in $ests; do
    rodar "$cen" "$e" "$pf" aq "${FARGS[@]}" || { FALHAS=$((FALHAS+1)); continue; }
    validar "$@" || return 3
  done
  mapfile -t ORD < <(ordem "$SEMENTE-$T-$cen-$pf" "$REPS" $ests)
  for item in "${ORD[@]}"; do
    rodar "$cen" "${item%% *}" "$pf" med "${FARGS[@]}" || { FALHAS=$((FALHAS+1)); continue; }
    validar "$@" || return 3
  done
}
hook(){ # argumentos "deploy|merge|JSON" "so|json|JSON" ...
  local a k ty pj
  { echo '#!/usr/bin/env bash'; echo "# Cenario da trilha $T, reaplicado pelo envoltorio do kubectl"
    printf 'K=(%q --kubeconfig %q); m=0\n' "$GB/kubectl" "$KCFG"
    echo 'p(){ local o; o=$("${K[@]}" "$@" 2>&1); echo "$(date -u +%T) $o"; case $o in *"no change"*) ;; *) m=1;; esac; }'
    for a in "$@"; do
      IFS='|' read -r k ty pj <<<"$a"
      case $k in deploy) k="deploy masa-consumer";; so) k="scaledobject masa-consumer-keda";; esac
      printf 'p -n lab patch %s --type=%s -p %q\n' "$k" "$ty" "$pj"
    done
    echo '[ $m = 0 ] || "${K[@]}" -n lab rollout status deploy/masa-consumer --timeout=80s || { echo "ROLLOUT_INCOMPLETO $(date -u +%T)"; "${K[@]}" -n lab get pods -o wide; }; true'
  } >"$D/hook.sh"
  echo "CENARIO [$T] $*" | tee -a "$D/hook.log"; EM_HOOK=1 bash "$D/hook.sh" >>"$D/hook.log" 2>&1
}
pos(){ python3 - "$1" "$SEL" "$PSEL" "$AFF0" "$TSC0" <<'PY'
import json, sys
c, sel, psel, a0, t0 = sys.argv[1], *map(json.loads, sys.argv[2:])
h, r = "kubernetes.io/hostname", "requiredDuringSchedulingIgnoredDuringExecution"
a, t = (a0, t0) if c == "padrao" else (None, None)
if c == "nodeaffinity": a = {"nodeAffinity": {r: {"nodeSelectorTerms": [{"matchExpressions": [{"key": h, "operator": "In", "values": ["tsc-local-worker"]}]}]}}}
elif c == "podaffinity": a = {"podAffinity": {r: [{"labelSelector": {"matchLabels": psel}, "namespaces": ["tsc-masa"], "topologyKey": h}]}}
elif c == "antiaffinity": a = {"podAntiAffinity": {r: [{"labelSelector": {"matchLabels": sel}, "topologyKey": h}]}}
elif c == "spread": t = [{"maxSkew": 1, "topologyKey": h, "whenUnsatisfiable": "DoNotSchedule", "labelSelector": {"matchLabels": sel}}]
# maxSurge 0 evita bloqueio de rollout com antiAffinity obrigatoria e 2 nos de trabalho
print(json.dumps({"spec": {"strategy": {"type": "RollingUpdate", "rollingUpdate": {"maxSurge": 0, "maxUnavailable": 1}},
                           "template": {"spec": {"affinity": a, "topologySpreadConstraints": t}}}}, separators=(",", ":")))
PY
}
relatorio(){ # nome cenario_base estrategia_base
  local REL pf cen ests; [ -s "$D/runs.txt" ] || return 1
  REL="04_resultado/reports/$1-$(date -u +%Y%m%dT%H%MZ)"; mkdir -p "$REL"
  while read -r pf cen; do
    mapfile -t R < <(awk -v p="$pf" -v c="$cen" '$4==p && $2==c {print "04_resultado/runs/"$1}' "$D/runs.txt")
    ests=$(awk -v p="$pf" -v c="$cen" '$4==p && $2==c {print $3}' "$D/runs.txt" | sort -u | tr '\n' ' ')
    if [[ $ests == *keda* && ( $ests == *greedy* || $ests == *refine* ) ]]; then
      python3 04_resultado/benchmark.py compare "${R[@]}" --output-dir "$REL/compare_${pf}_${cen}" || echo "AVISO [$T] compare $pf $cen"
    fi
  done < <(awk '{print $4, $2}' "$D/runs.txt" | sort -u)
  python3 "$W/analise.py" --runs "$D/runs.txt" --raiz 04_resultado/runs --saida "$REL" \
    --base-cen "$2" --base-est "$3" --semente "$SEMENTE" || return 1
  cp "$D/runs.txt" "$REL/runs_utilizados.txt"
  [ -f "$D/aquecimento.txt" ] && cp "$D/aquecimento.txt" "$REL/aquecimento_descartado.txt"
  [ -f "$D/hook.log" ] && cp "$D/hook.log" "$REL/cenarios_aplicados.log"
  echo "$REL" >"$D/rel.txt"
}
baixar_bact(){ python3 - <<'PY'
import hashlib, pathlib, urllib.request
D = pathlib.Path("/workspace/dados/fasta")
L = ["# Manifesto - trechos bacterianos (NCBI nuccore, efetch seq_start=1 seq_stop=40000)", "",
     "| Acesso | Descricao | Trecho | Bases | SHA-256 | Arquivo |", "|---|---|---|---|---|---|"]
for acc in ("NC_000913.3", "NC_003197.2"):
    u = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=nuccore&rettype=fasta&retmode=text"
         f"&id={acc}&seq_start=1&seq_stop=40000&tool=tsc_kubernetes")
    t = urllib.request.urlopen(u, timeout=120).read().decode().strip().splitlines()
    s = "".join(t[1:]).upper()
    assert t[0].startswith(">") and len(s) == 40000 and not set(s) - set("ACGTN"), acc
    n = f"bact_{acc}_1-40000.fasta"; (D / n).write_text(t[0] + "\n" + s + "\n")
    h = hashlib.sha256(s.encode()).hexdigest(); print("BACT", acc, len(s), h)
    L.append(f"| {acc} | {t[0][1:].split(' ', 1)[-1][:60]} | 1-40000 | {len(s)} | {h} | {n} |")
pathlib.Path("/workspace/exec/T5/MANIFESTO_BACTERIAS.md").write_text("\n".join(L) + "\n")
PY
}

case $T in
  ferramentas) ferramentas && fim OK; fim FALHA;;
  limpar) limpar; fim OK;;
  T1) subir || fim FALHA; REPS=10
      FARGS=("${FL[@]}"); bloco padrao low "keda greedy refine"; [ $? -eq 3 ] && fim INVALIDO
      FARGS=("${FM[@]}"); bloco padrao medium "keda greedy refine"; [ $? -eq 3 ] && fim INVALIDO
      relatorio t1-robustez padrao keda || fim FALHA;;
  T2) subir || fim FALHA; FARGS=("${FM[@]}")
      rodar pre keda medium aq "${FM[@]}" || fim FALHA
      SEL=$(kc -n lab get deploy masa-consumer -o json | jq -c '.spec.selector.matchLabels')
      PSEL=$(kc -n tsc-masa get deploy masa-producer -o json | jq -c '.spec.selector.matchLabels')
      AFF0=$(kc -n lab get deploy masa-consumer -o json | jq -c '.spec.template.spec.affinity')
      TSC0=$(kc -n lab get deploy masa-consumer -o json | jq -c '.spec.template.spec.topologySpreadConstraints')
      echo "EVIDENCIA [$T] consumer=$SEL producer=$PSEL affinity0=$AFF0 spread0=$TSC0"
      for c in padrao nodeaffinity podaffinity antiaffinity spread; do
        hook "deploy|merge|$(pos $c)" 'so|merge|{"spec":{"minReplicaCount":2,"maxReplicaCount":2}}'
        case $c in padrao) k=();; nodeaffinity) k=(tem:affinity.nodeAffinity);; podaffinity) k=(tem:affinity.podAffinity);;
          antiaffinity) k=(tem:affinity.podAntiAffinity);; spread) k=(tem:topologySpreadConstraints);; esac
        bloco "$c" medium keda "${k[@]}" so:spec.minReplicaCount=2 so:spec.maxReplicaCount=2; [ $? -eq 3 ] && fim INVALIDO
      done
      relatorio t2-posicionamento padrao keda || fim FALHA;;
  T3) subir || fim FALHA; FARGS=("${FM[@]}")
      rodar pre keda medium aq "${FM[@]}" || fim FALHA
      SO=$(kc -n lab get scaledobject masa-consumer-keda -o json) || fim FALHA
      I=$(jq '.spec.triggers|map(.type)|index("prometheus")' <<<"$SO"); TH0=$(jq -r ".spec.triggers[${I:-0}].metadata.threshold" <<<"$SO")
      MIN0=$(jq -c '.spec.minReplicaCount' <<<"$SO"); MAX0=$(jq -c '.spec.maxReplicaCount' <<<"$SO")
      [[ $I =~ ^[0-9]+$ && $TH0 =~ ^[0-9.]+$ ]] || { echo "EVIDENCIA [$T] trigger/threshold inesperados: $I $TH0"; fim FALHA; }
      TH1=$(python3 -c "print('%g' % (float('$TH0') / 2))")
      echo "EVIDENCIA [$T] trigger=$I threshold=$TH0 agressivo=$TH1 min=$MIN0 max=$MAX0"
      mm(){ echo "so|merge|{\"spec\":{\"minReplicaCount\":$1,\"maxReplicaCount\":$2}}"; }
      th(){ echo "so|json|[{\"op\":\"replace\",\"path\":\"/spec/triggers/$I/metadata/threshold\",\"value\":\"$1\"}]"; }
      Q=so:spec.triggers.$I.metadata.threshold
      hook "$(mm "$MIN0" "$MAX0")" "$(th "$TH0")"; bloco base medium keda "$Q=$TH0"; [ $? -eq 3 ] && fim INVALIDO
      hook "$(mm "$MIN0" "$MAX0")" "$(th "$TH1")"; bloco agressiva medium keda "$Q=$TH1"; [ $? -eq 3 ] && fim INVALIDO
      hook "$(mm 1 1)" "$(th "$TH0")"; bloco fixa1 medium keda so:spec.minReplicaCount=1 so:spec.maxReplicaCount=1; [ $? -eq 3 ] && fim INVALIDO
      hook "$(mm 2 2)" "$(th "$TH0")"; bloco fixa2 medium keda so:spec.minReplicaCount=2 so:spec.maxReplicaCount=2; [ $? -eq 3 ] && fim INVALIDO
      relatorio t3-hpa base keda || fim FALHA;;
  T4) subir || fim FALHA; FARGS=("${FM[@]}")
      R0=$(kc -n lab get deploy masa-consumer -o json | jq -c '.spec.template.spec.containers[0].resources // {}')
      echo "EVIDENCIA [$T] resources_originais=$R0"
      for c in original baixo medio alto; do
        case $c in original) R=$R0;;
          baixo) R=$(jq -c '.requests.cpu="250m"|.limits.cpu="500m"' <<<"$R0");;
          medio) R=$(jq -c '.requests.cpu="500m"|.limits.cpu="1"' <<<"$R0");;
          alto)  R=$(jq -c '.requests.cpu="1"|.limits.cpu="2"' <<<"$R0");; esac
        RQ=$(jq -r '.requests.cpu // "None"' <<<"$R"); LM=$(jq -r '.limits.cpu // "None"' <<<"$R")
        hook "deploy|json|[{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/resources\",\"value\":$R}]"
        bloco "$c" medium "keda greedy" "tmpl:containers.0.resources.requests.cpu=$RQ" "tmpl:containers.0.resources.limits.cpu=$LM"
        [ $? -eq 3 ] && fim INVALIDO
      done
      relatorio t4-recursos original keda || fim FALHA;;
  T5) subir || fim FALHA; baixar_bact || fim FALHA
      ROT=low-bacteria; FARGS=("${FB[@]}"); bloco bacteria low "keda greedy refine"; [ $? -eq 3 ] && fim INVALIDO
      relatorio t5-bacterias bacteria keda || fim FALHA
      cp "$D/MANIFESTO_BACTERIAS.md" "$(cat "$D/rel.txt")/";;
  *) echo "trilha desconhecida: $T"; fim FALHA;;
esac
[ "$FALHAS" -eq 0 ] && fim OK
fim PARCIAL
