#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
project=$(dirname "$root")
mkdir -p "$root/bin" "$root/data" "$root/runtime" "$root/results/kse" "$root/upstream"

fetch_binary() {
    name=$1
    url=$2
    digest=$3
    if [ ! -x "$root/bin/$name" ]; then
        curl -fsSL --retry 2 -o "$root/runtime/$name.download" "$url"
        printf '%s  %s\n' "$digest" "$root/runtime/$name.download" | sha256sum -c -
        mv "$root/runtime/$name.download" "$root/bin/$name"
        chmod 755 "$root/bin/$name"
    fi
}

fetch_binary kind \
    https://github.com/kubernetes-sigs/kind/releases/download/v0.27.0/kind-linux-amd64 \
    a6875aaea358acf0ac07786b1a6755d08fd640f4c79b7a2e46681cc13f49a04b
fetch_binary kubectl \
    https://dl.k8s.io/release/v1.32.2/bin/linux/amd64/kubectl \
    4f6a959dcc5b702135f8354cc7109b542a2933c46b808b248a214c1f69f817ea

kind="$root/bin/kind"
kube() { "$root/bin/kubectl" --kubeconfig "$root/kubeconfig" "$@"; }
if ! "$kind" get clusters | grep -Fxq tsc-local; then
    sh "$root/create-cluster.sh"
fi

[ "$(kube config current-context)" = kind-tsc-local ] || {
    echo "The project kubeconfig does not use kind-tsc-local." >&2
    exit 1
}
case "$(kube config view -o 'jsonpath={.clusters[0].cluster.server}')" in
    https://127.0.0.1:*) ;;
    *) echo "Refusing a non-local Kubernetes endpoint." >&2; exit 1 ;;
esac
for node in tsc-local-control-plane tsc-local-worker tsc-local-worker2; do
    docker inspect "$node" --format '{{range .Mounts}}{{println .Source .Destination}}{{end}}' |
        grep -Fx "$root/data /var/tsc-data" > /dev/null || {
            echo "$node does not have the project data mount; refusing to continue." >&2
            exit 1
        }
done
kube get nodes > /dev/null
if kube -n tsc-masa get deployment masa-producer > /dev/null 2>&1; then
    echo "The application is already installed. Refusing to replace running workloads." >&2
    exit 1
fi

source_dir="$root/upstream/dynamic-scheduler"
if [ ! -d "$source_dir/.git" ]; then
    git clone --filter=blob:none --no-checkout \
        https://github.com/pedromoritz/dynamic-scheduler.git "$source_dir"
    git -C "$source_dir" sparse-checkout init --no-cone
    git -C "$source_dir" sparse-checkout set --no-cone /GreedyLB.py /RefineLB.py /kse.py
    git -C "$source_dir" checkout --detach def0b81b37953535213fc1b3d1bf04649a353b72
    git -C "$source_dir" apply "$root/kse-misfire.patch"
fi
[ "$(git -C "$source_dir" rev-parse HEAD)" = def0b81b37953535213fc1b3d1bf04649a353b72 ] || {
    echo "Unexpected KSE source revision." >&2
    exit 1
}
git -C "$source_dir" diff -- GreedyLB.py RefineLB.py | cmp -s - "$root/kse-misfire.patch" || {
    echo "KSE source does not match the recorded local patch." >&2
    exit 1
}

curl -fsSL --retry 2 -o "$root/runtime/keda-2.17.2.yaml" \
    https://github.com/kedacore/keda/releases/download/v2.17.2/keda-2.17.2.yaml
curl -fsSL --retry 2 -o "$root/runtime/metrics-server-0.7.2.yaml" \
    https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.7.2/components.yaml
mkdir -p "$root/runtime/metrics-server-image"
curl -fsSL --retry 2 -o "$root/runtime/metrics-server-image/metrics-server" \
    https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.7.2/metrics-server-linux-amd64
printf '%s  %s\n' \
    3c0e36179bdae577ed615cee7eb464d6243febd41c0482ebcb74a7edafa3cba3 \
    "$root/runtime/metrics-server-image/metrics-server" | sha256sum -c -
chmod 755 "$root/runtime/metrics-server-image/metrics-server"
docker build -f "$root/metrics-server.Dockerfile" -t tsc/metrics-server:v0.7.2 \
    "$root/runtime/metrics-server-image"
docker compose -p 01_projeto -f "$project/01_aplicacoes/compose.yaml" build
docker compose -p tsc-local-kse -f "$root/compose.yaml" build

for image in ghcr.io/kedacore/keda:2.17.2 \
    ghcr.io/kedacore/keda-metrics-apiserver:2.17.2 \
    ghcr.io/kedacore/keda-admission-webhooks:2.17.2 prom/prometheus:v2.55.1; do
    docker image inspect "$image" > /dev/null 2>&1 || docker pull "$image"
done
"$kind" load docker-image --name tsc-local \
    01_projeto-masa-producer:latest 01_projeto-masa-consumer:latest \
    tsc/metrics-server:v0.7.2 ghcr.io/kedacore/keda:2.17.2 \
    ghcr.io/kedacore/keda-metrics-apiserver:2.17.2 \
    ghcr.io/kedacore/keda-admission-webhooks:2.17.2 prom/prometheus:v2.55.1

kube apply -f "$root/runtime/metrics-server-0.7.2.yaml"
kube -n kube-system patch deployment metrics-server --type=merge -p \
    '{"spec":{"template":{"spec":{"containers":[{"name":"metrics-server","image":"tsc/metrics-server:v0.7.2","imagePullPolicy":"IfNotPresent","args":["--cert-dir=/tmp","--secure-port=10250","--kubelet-preferred-address-types=InternalIP,ExternalIP,Hostname","--kubelet-use-node-status-port","--metric-resolution=15s","--kubelet-insecure-tls"]}]}}}}'
kube -n kube-system rollout status deployment/metrics-server --timeout=180s

kube apply --server-side --force-conflicts -f "$root/runtime/keda-2.17.2.yaml"
for deployment in keda-operator keda-metrics-apiserver keda-admission; do
    kube -n keda patch deployment "$deployment" --type=json -p \
        '[{"op":"replace","path":"/spec/template/spec/containers/0/imagePullPolicy","value":"IfNotPresent"}]'
done
for deployment in keda-operator keda-metrics-apiserver keda-admission; do
    kube -n keda rollout status "deployment/$deployment" --timeout=180s
done
kube apply -f "$root/application.yaml"
kube -n tsc-masa rollout status deployment/masa-producer --timeout=180s
kube -n lab rollout status deployment/masa-consumer --timeout=180s
kube -n monitoring rollout status deployment/prometheus --timeout=180s
kube apply -f "$root/keda-scaledobject.yaml"
kube -n lab wait --for=condition=Ready scaledobject/masa-consumer-keda --timeout=120s
echo "Local application and KEDA installed. Verify storage before experiments."
