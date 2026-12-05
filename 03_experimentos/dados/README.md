# Dados - sequências de DNA usadas nos experimentos

Sequências reais obtidas do NCBI (banco nuccore, E-utilities `efetch`, formato FASTA).
Vírus: genomas completos, baixados por `02_kubernetes/run/sequencias/baixar_sequencias.py`.
Bactérias: trechos das posições 1 a 40000 (`seq_start=1&seq_stop=40000`), baixados por `02_kubernetes/run/rodada23/trilhas.sh`.
SHA-256 calculado sobre a sequência sem cabeçalho e sem quebras de linha (o mesmo valor registrado em `run_info.json`).

| Arquivo | Acesso | Organismo (cabeçalho FASTA) | Tipo | Bases | GC % | SHA-256 | Uso nos experimentos |
|---|---|---|---|---|---|---|---|
| `low_NC_001802.1.fasta` | NC_001802.1 | Human immunodeficiency virus 1, complete genome | Virus | 9181 | 42.12 | `0cfba8731832840b1328eac809832dc2b51586d242b5236887f35ae0ae855ea6` | Perfil low (par HIV-1 x HIV-2): rodadas 21 e 22, trilha T1 |
| `low_NC_001722.1.fasta` | NC_001722.1 | Human immunodeficiency virus 2, complete genome | Virus | 10359 | 45.66 | `63f5981431b47f27d5b8e58d04469368412e72f379c75b0a6c19d5ce0842a246` | Perfil low (par HIV-1 x HIV-2): rodadas 21 e 22, trilha T1 |
| `medium_NC_045512.2.fasta` | NC_045512.2 | Severe acute respiratory syndrome coronavirus 2 isolate Wuhan-Hu-1, complete genome | Virus | 29903 | 37.97 | `7d5621cd3b3e498d0c27fcca9d3d3c5168c7f3d3f9776f3005c7011bd90068ca` | Perfil medium (par SARS-CoV-2 x RaTG13): rodadas 21 e 22, trilhas T1 a T4 |
| `medium_MN996532.2.fasta` | MN996532.2 | Bat coronavirus RaTG13, complete genome | Virus | 29855 | 38.03 | `0a2e5c9ea4fc35a0eba78e61f2ff3aa80586841420756280cf3e954ef56186c9` | Perfil medium (par SARS-CoV-2 x RaTG13): rodadas 21 e 22, trilhas T1 a T4 |
| `bact_NC_000913.3_1-40000.fasta` | NC_000913.3:1-40000 | Escherichia coli str. K-12 substr. MG1655, complete genome | Bacteria (trecho 1-40000) | 40000 | 51.97 | `f25d2c0ad8c3811e7197a6ddfef878af9743fd3d691dcf6d49808b85bca0ebc4` | Trilha T5 (par E. coli x Salmonella, perfil low-bacteria) |
| `bact_NC_003197.2_1-40000.fasta` | NC_003197.2:1-40000 | Salmonella enterica subsp. enterica serovar Typhimurium str. LT2, complete genome | Bacteria (trecho 1-40000) | 40000 | 49.58 | `a4aad711704d811611d63e26def86fc23b1b0d9b792ef980c50d5dfbd2ebd05d` | Trilha T5 (par E. coli x Salmonella, perfil low-bacteria) |

Pares comparados: HIV-1 x HIV-2 (low); SARS-CoV-2 x RaTG13 (medium); E. coli K-12 x Salmonella LT2 (T5).
Os genomas dos fagos T7 e T3 foram baixados mas não executados (o perfil high exige mais de 1 MiB por sequência) e não constam aqui.
