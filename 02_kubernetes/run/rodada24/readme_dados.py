import glob, hashlib, os, pathlib, sys
D, RUNS = pathlib.Path(sys.argv[1]), sys.argv[2]
USO = {"low": "Perfil low: HIV-1 x HIV-2", "medium": "Perfil medium: SARS-CoV-2 x RaTG13",
       "bact": "Trilha T5: E. coli K-12 x Salmonella LT2 (trechos 1-40000)"}
runs = {}
for p in glob.glob(os.path.join(RUNS, "*", "*.json*")):
    runs.setdefault(os.path.dirname(p), []).append(pathlib.Path(p).read_text(errors="replace"))
L = ["# Dados - sequências de DNA usadas nos experimentos", "",
     "Sequências reais do NCBI (nuccore, E-utilities `efetch`, FASTA). Vírus: genomas completos "
     "(`02_kubernetes/run/sequencias/baixar_sequencias.py`). Bactérias: posições 1 a 40000 "
     "(`02_kubernetes/run/rodada23/trilhas.sh`, função `baixar_bact`).", "",
     "SHA-256 calculado sobre a sequência sem cabeçalho e sem quebras de linha. A coluna *Runs* conta os runs versionados "
     "em `04_resultado/runs` que registram exatamente este acesso, tamanho e SHA-256.", "",
     "| Arquivo | Acesso | Organismo (cabeçalho FASTA) | Bases | GC % | SHA-256 | Uso | Runs |",
     "|---|---|---|---|---|---|---|---|"]
for f in sorted(D.glob("*.fasta")):
    t = f.read_text().splitlines()
    s = "".join(x.strip() for x in t[1:]).upper()
    if not t or not t[0].startswith(">") or not s or set(s) - set("ACGTN"):
        raise SystemExit(f"{f.name}: FASTA invalido")
    h = hashlib.sha256(s.encode()).hexdigest()
    acc, org = (t[0][1:].split(" ", 1) + [""])[:2]
    chave = f"{acc} ({len(s)} bp, sha256 {h})"
    n = sum(any(chave in x for x in v) for v in runs.values())
    if n == 0:
        raise SystemExit(f"{f.name}: nenhum run versionado registra {chave}")
    gc = (s.count("G") + s.count("C")) * 100 / len(s)
    print(f"{f.name}: bases={len(s)} GC={gc:.2f}% runs={n}")
    L.append(f"| `{f.name}` | {acc} | {org} | {len(s)} | {gc:.2f} | `{h}` | {USO[f.name.split('_')[0]]} | {n} |")
L += ["", "Os genomas dos fagos T7 e T3 foram baixados, mas não executados, e não constam aqui."]
(D / "README.md").write_text("\n".join(L) + "\n")
