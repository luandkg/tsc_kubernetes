import json, os, sys
run, checks, tr = sys.argv[1], sys.argv[2:], os.environ.get("TR", "?")
def get(o, path):
    for k in path.split("."):
        if isinstance(o, list):
            try: o = o[int(k)]
            except (ValueError, IndexError): return None
        elif isinstance(o, dict): o = o.get(k)
        else: return None
        if o is None: return None
    return o
snaps = [json.loads(l) for l in open(run + "/cluster.jsonl") if l.strip()]
cfg = json.load(open(run + "/configuration.json"))
err = []
for c in checks:
    tipo, resto = c.split(":", 1)
    if tipo in ("tmpl", "tem", "sem"):
        for i, s in enumerate(snaps):
            spec = s["deployment"]["spec"]["template"]["spec"]
            if tipo == "tmpl":
                p, v = resto.split("=", 1); g = get(spec, p)
                if str(g) != v: err.append(f"snapshot{i}: {p}={g} (esperado {v})")
            elif tipo == "tem" and get(spec, resto) is None: err.append(f"snapshot{i}: {resto} ausente")
            elif tipo == "sem" and get(spec, resto) is not None: err.append(f"snapshot{i}: {resto} presente")
    elif tipo == "so":
        p, v = resto.split("=", 1); g = get(cfg.get("scaledobject") or {}, p)
        if str(g) != v: err.append(f"scaledobject: {p}={g} (esperado {v})")
nome = os.path.basename(run.rstrip("/"))
if err:
    print(f"INVALIDO trilha={tr} run={nome}: " + "; ".join(err[:4])); sys.exit(1)
print(f"VALIDO trilha={tr} run={nome} verificacoes={len(checks)}")
