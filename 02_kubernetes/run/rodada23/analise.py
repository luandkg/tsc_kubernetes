#!/usr/bin/env python3
"""Analise estatistica, elasticidade, distribuicao e custo (somente stdlib)."""
import argparse, csv, json, math, random, statistics as st
from datetime import datetime
from pathlib import Path
PRECO_VCPU_H, PRECO_GB_H = 0.04048, 0.004445
FONTE = "AWS Fargate, Linux/x86, US East (N. Virginia), sob demanda: US$ 0,04048/vCPU-h e US$ 0,004445/GB-h"
METR = ["throughput", "avg_latency_seconds", "p95_latency_seconds", "avg_queue_seconds", "avg_execution_seconds",
        "replicas_ready_media", "reacao_s", "provisionamento_s", "cpu_consumidor_m", "mem_consumidor_mi",
        "concentracao_max_no", "nos_distintos", "vcpu_h", "custo_usd_por_req"]
def ts(v): return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
def cpu_m(v):
    v = v.strip(); return float(v[:-1]) if v.endswith("m") else float(v) * 1000
def mem_mi(v):
    v = v.strip()
    for s, f in (("Ki", 1 / 1024), ("Mi", 1), ("Gi", 1024)):
        if v.endswith(s): return float(v[:-2]) * f
    return float(v) / 1024 ** 2
def run_metrics(d):
    m = list(csv.DictReader(open(d / "metrics.csv")))[0]
    r = {k: float(m[k]) for k in ("batch_wall_seconds", "avg_latency_seconds", "p95_latency_seconds",
                                  "avg_queue_seconds", "avg_execution_seconds")}
    r.update(requests=int(m["requests"]), completed=int(m["completed"]), failed=int(m["failed"]))
    r["throughput"] = r["completed"] / r["batch_wall_seconds"]
    subs = [ts(json.loads(l)["time"]) for l in open(d / "submitted.jsonl") if l.strip()]
    t0 = min(subs); t1 = t0 + r["batch_wall_seconds"]
    R, U, N, P = [], {}, {}, {}
    am = d / "amostras.csv"
    if am.exists():
        for line in open(am):
            f = line.strip().split(",")
            if len(f) < 4: continue
            try: t = float(f[1])
            except ValueError: continue
            try:
                if f[0] == "R": R.append((t, int(f[2] or 0), int(f[3] or 0)))
                elif f[0] == "U" and len(f) >= 5 and t0 <= t <= t1:
                    U.setdefault(t, [0.0, 0.0]); U[t][0] += cpu_m(f[3]); U[t][1] += mem_mi(f[4])
                elif f[0] == "N" and len(f) >= 5 and t0 <= t <= t1: N.setdefault(f[2], []).append(cpu_m(f[3]))
                elif f[0] == "P" and len(f) >= 6 and t0 <= t <= t1 and f[4] == "Running" and f[5] == "True":
                    P.setdefault(t, {}); P[t][f[3]] = P[t].get(f[3], 0) + 1
            except ValueError: continue
    Rw = [x for x in R if t0 <= x[0] <= t1]
    r["replicas_ready_media"] = st.mean(x[2] for x in Rw) if Rw else None
    rs = sum(a[2] * (b[0] - a[0]) for a, b in zip(Rw, Rw[1:])) if len(Rw) > 1 else None
    r["replica_segundos"] = rs
    pre = [x for x in R if x[0] <= t0]
    base = pre[-1][1] if pre else (Rw[0][1] if Rw else None)
    r["reacao_s"] = r["provisionamento_s"] = None
    if base is not None:
        up = next((x for x in R if x[0] > t0 and x[1] > base), None)
        if up:
            r["reacao_s"] = up[0] - t0
            pr = next((x for x in R if x[0] >= up[0] and x[2] >= up[1]), None)
            if pr: r["provisionamento_s"] = pr[0] - up[0]
    r["cpu_consumidor_m"] = st.mean(v[0] for v in U.values()) if U else None
    r["mem_consumidor_mi"] = st.mean(v[1] for v in U.values()) if U else None
    r["amostras_uso_consumidor"] = len(U)
    for n, v in N.items(): r[f"cpu_no_{n}_m"] = st.mean(v)
    if P:
        r["concentracao_max_no"] = st.mean(max(c.values()) / sum(c.values()) for c in P.values())
        r["nos_distintos"] = st.mean(len(c) for c in P.values())
    else: r["concentracao_max_no"] = r["nos_distintos"] = None
    snaps = [json.loads(l) for l in open(d / "cluster.jsonl") if l.strip()]
    req = snaps[-1]["deployment"]["spec"]["template"]["spec"]["containers"][0].get("resources", {}).get("requests", {})
    vcpu = cpu_m(req["cpu"]) / 1000 if req.get("cpu") else None
    gb = mem_mi(req["memory"]) / 1024 if req.get("memory") else None
    r["base_custo"] = "requests"
    rep = r["replicas_ready_media"]
    if vcpu is None and r["cpu_consumidor_m"] is not None and rep:
        vcpu = r["cpu_consumidor_m"] / 1000 / rep; r["base_custo"] = "uso_medido"
    if gb is None and r["mem_consumidor_mi"] is not None and rep:
        gb = r["mem_consumidor_mi"] / 1024 / rep; r["base_custo"] = "uso_medido"
    if rs and vcpu is not None and gb is not None:
        h = rs / 3600; r["vcpu_h"] = vcpu * h; r["gb_h"] = gb * h
        r["custo_usd"] = r["vcpu_h"] * PRECO_VCPU_H + r["gb_h"] * PRECO_GB_H
        r["custo_usd_por_req"] = r["custo_usd"] / max(r["completed"], 1)
    else: r["vcpu_h"] = r["gb_h"] = r["custo_usd"] = r["custo_usd_por_req"] = None
    return r
def ic95(v, rng):
    if len(v) < 2: return None, None
    b = sorted(st.mean(rng.choices(v, k=len(v))) for _ in range(5000)); return b[124], b[4874]
def perm(a, b, rng):
    if len(a) < 2 or len(b) < 2: return None
    obs = abs(st.mean(a) - st.mean(b)); pool = list(a + b); n = len(a); c = 0
    for _ in range(5000):
        rng.shuffle(pool)
        if abs(st.mean(pool[:n]) - st.mean(pool[n:])) >= obs - 1e-12: c += 1
    return (c + 1) / 5001
def fmt(x): return "—" if x is None else f"{x:.4g}"
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs"); ap.add_argument("--raiz", required=True); ap.add_argument("--saida", required=True)
    ap.add_argument("--base-cen"); ap.add_argument("--base-est"); ap.add_argument("--semente", type=int, default=1)
    ap.add_argument("--sintese", action="store_true")
    a = ap.parse_args(); raiz = Path(a.raiz); out = Path(a.saida); out.mkdir(parents=True, exist_ok=True)
    rows = []
    if a.sintese:
        for c in sorted(raiz.glob("*/cenario.json")):
            j = json.loads(c.read_text())
            if not j.get("aquecimento"): rows.append((c.parent.name, f'{j["trilha"]}:{j["cenario"]}', j["estrategia"], j["perfil"]))
    else:
        rows = [tuple(l.split()) for l in open(a.runs) if len(l.split()) == 4]
    dados = []
    for rid, cen, est, pf in rows:
        try: m = run_metrics(raiz / rid)
        except Exception as e: print(f"AVISO analise {rid}: {e}"); continue
        m.update(run=rid, cenario=cen, estrategia=est, perfil=pf); dados.append(m)
    if not dados: raise SystemExit("sem dados para analise")
    fixos = ["run", "perfil", "cenario", "estrategia"]
    cols = fixos + sorted({k for d in dados for k in d} - set(fixos))
    with open(out / "runs_detalhe.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(dados)
    rng = random.Random(a.semente); grupos = {}
    for d in dados: grupos.setdefault((d["perfil"], d["cenario"], d["estrategia"]), []).append(d)
    res = []
    for (pf, cen, est), g in sorted(grupos.items()):
        r = {"perfil": pf, "cenario": cen, "estrategia": est, "n": len(g)}
        for k in METR:
            v = [x[k] for x in g if x.get(k) is not None]
            lo, hi = ic95(v, rng)
            r.update({f"{k}_n": len(v), f"{k}_media": st.mean(v) if v else None,
                      f"{k}_dp": st.stdev(v) if len(v) > 1 else None, f"{k}_ic95_inf": lo, f"{k}_ic95_sup": hi})
        res.append(r)
    with open(out / "resumo.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0])); w.writeheader(); w.writerows(res)
    testes = []
    def cmp(tipo, ga, gb, ka, kb):
        for k in METR:
            va = [x[k] for x in ga if x.get(k) is not None]; vb = [x[k] for x in gb if x.get(k) is not None]
            p = perm(va, vb, rng)
            if p is None: continue
            ma, mb = st.mean(va), st.mean(vb)
            testes.append({"tipo": tipo, "grupo": ka, "baseline": kb, "metrica": k, "media_grupo": ma,
                           "media_baseline": mb, "diferenca_pct": (ma - mb) * 100 / mb if mb else None, "p_permutacao": p})
    if not a.sintese:
        for (pf, cen, est), g in sorted(grupos.items()):
            if a.base_cen and cen != a.base_cen and (pf, a.base_cen, est) in grupos:
                cmp("cenario_vs_baseline", g, grupos[(pf, a.base_cen, est)], f"{pf}/{cen}/{est}", f"{pf}/{a.base_cen}/{est}")
            if a.base_est and est != a.base_est and (pf, cen, a.base_est) in grupos:
                cmp("estrategia_vs_baseline", g, grupos[(pf, cen, a.base_est)], f"{pf}/{cen}/{est}", f"{pf}/{cen}/{a.base_est}")
    if testes:
        with open(out / "testes.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(testes[0])); w.writeheader(); w.writerows(testes)
    L = ["# Resumo da análise", "", f"Semente: {a.semente}. IC95: bootstrap percentil (5000 reamostragens) da média. "
         "Testes: permutação bicaudal da diferença de médias (5000 permutações) contra o baseline.",
         f"Custo: réplica·s prontas × (vCPU × preço vCPU-h + GB × preço GB-h) / 3600; base = requests do consumidor, "
         f"ou uso medido quando não há requests (coluna base_custo). Preço de referência: {FONTE}.", "",
         "| Perfil | Cenário | Estratégia | n | Vazão req/s [IC95] | Latência média s | p95 s | Fila s | Execução s | Réplicas | Reação s | Provisão s | CPU consumidor m | Conc. máx. nó | US$/req |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res:
        g = lambda k: r[f"{k}_media"]
        L.append(f'| {r["perfil"]} | {r["cenario"]} | {r["estrategia"]} | {r["n"]} | {fmt(g("throughput"))} [{fmt(r["throughput_ic95_inf"])}; {fmt(r["throughput_ic95_sup"])}] | '
                 f'{fmt(g("avg_latency_seconds"))} | {fmt(g("p95_latency_seconds"))} | {fmt(g("avg_queue_seconds"))} | {fmt(g("avg_execution_seconds"))} | '
                 f'{fmt(g("replicas_ready_media"))} | {fmt(g("reacao_s"))} | {fmt(g("provisionamento_s"))} | {fmt(g("cpu_consumidor_m"))} | '
                 f'{fmt(g("concentracao_max_no"))} | {fmt(g("custo_usd_por_req"))} |')
    sig = [t for t in testes if t["p_permutacao"] < 0.05]
    L += ["", f"## Diferenças com p < 0,05 ({len(sig)} de {len(testes)} testes; sem correção para comparações múltiplas)", ""]
    L += [f'- {t["grupo"]} vs {t["baseline"]}: {t["metrica"]} {fmt(t["media_grupo"])} vs {fmt(t["media_baseline"])} '
          f'({fmt(t["diferenca_pct"])}%, p={t["p_permutacao"]:.4f})' for t in sig]
    (out / "RESUMO.md").write_text("\n".join(L) + "\n")
    print(f"ANALISE=OK grupos={len(res)} testes={len(testes)} saida={out}")
if __name__ == "__main__": main()
