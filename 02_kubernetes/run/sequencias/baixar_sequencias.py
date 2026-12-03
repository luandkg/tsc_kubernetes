import datetime, hashlib, os, pathlib, re, time, urllib.request

D = pathlib.Path(os.environ.get("FASTA_DIR", "/workspace/dados/fasta"))
D.mkdir(parents=True, exist_ok=True)
PARES = {
    "low":    ["NC_001802.1", "NC_001722.1"],
    "medium": ["NC_045512.2", "MN996532.2"],
    "high":   ["NC_001604.1", "NC_003298.1"],
}
URL = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
       "?db=nuccore&id={}&rettype=fasta&retmode=text&tool=tsc_kubernetes")
agora = datetime.datetime.now(datetime.timezone.utc)
linhas = [
    "# Manifesto de sequências reais (NCBI nuccore)", "",
    f"Data de acesso (UTC): {agora:%Y-%m-%dT%H:%MZ}", "",
    "| Perfil | Acesso | Descrição | Bases | ACGT % | SHA-256 (sequência) | Arquivo |",
    "|---|---|---|---|---|---|---|",
]
for perfil, ids in PARES.items():
    for acc in ids:
        txt = urllib.request.urlopen(URL.format(acc), timeout=120).read().decode()
        cab, *corpo = txt.strip().splitlines()
        seq = "".join(corpo).upper()
        if not cab.startswith(">") or not seq:
            raise SystemExit(f"{acc}: resposta invalida")
        outros = "".join(sorted(set(re.sub(r"[ACGTN]", "", seq)))) or "-"
        acgt = sum(seq.count(b) for b in "ACGT") / len(seq) * 100
        h = hashlib.sha256(seq.encode()).hexdigest()
        arq = D / f"{perfil}_{acc}.fasta"
        arq.write_text(cab + "\n" + seq + "\n")
        desc = cab[1:].split(" ", 1)[-1][:60]
        print(f"{perfil:6} {acc:12} bases={len(seq):7} ACGT={acgt:6.2f}% outros={outros} {desc}")
        linhas.append(f"| {perfil} | {acc} | {desc} | {len(seq)} | {acgt:.2f} | `{h}` | `{arq.name}` |")
        time.sleep(1)
linhas += ["", "Arquivos FASTA ficam fora do Git (.gitignore). Reprodução: baixar pelos acessos e conferir o SHA-256."]
(D.parent / "MANIFESTO_SEQUENCIAS.md").write_text("\n".join(linhas) + "\n")
print("MANIFESTO=OK")
