# Nota ao autor - execucoes em sandbox (branch experimento/execucao-sandbox)

@luandkg, esta nota resume as execucoes feitas por Douglas Santos Louro (@Douglasdsl) nesta branch, em Docker-in-Docker isolado (4 CPUs, 3,5 GiB), com cluster kind de 3 nos.

## Alteracoes no projeto
- .gitignore na raiz: dados brutos, SQLite, work.tmp, artefatos de build e estado local do kind; resultados curados em 04_resultado continuam versionados.
- 01_aplicacoes/masa-consumer/Dockerfile: autoreconf -fiv antes do configure (config.guess/config.sub ausentes impediam o build em ambiente limpo).
- 02_kubernetes/run/experiment.py: opcoes --fasta-a/--fasta-b para sequencias reais; manifesto e script de download em 02_kubernetes/run/sequencias/.
- 02_kubernetes/run/rodada23/: scripts da rodada 23 (trilhas, amostragem, validacao, analise estatistica), para reproducao.

## Pontos do projeto que merecem correcao
1. metrics-server: o conteiner nao declara porta e o Service aponta para a porta nomeada https; o APIService fica sem endpoint (MissingEndpoints). Contornado em execucao com targetPort=10250 (--secure-port). Sugestao: declarar containerPort 10250 com name https.
2. test_storage.py exige producer e consumer em nos diferentes, mas o agendamento nao garante isso (falha intermitente). Sugestao: antiAffinity ou nodeSelector no teste.
3. create-cluster.sh espera ferramentas em 02_kubernetes/bin (kind v0.27.0), ausentes no repositorio; vale documentar a instalacao.
4. O perfil high exige mais de 1 MiB por sequencia; como o custo do MASA cresce com m x n, genomas reais completos ficam inviaveis neste ambiente.
5. O executor coleta CPU/memoria a cada 30 s; em lotes curtos nao ha amostras. A rodada 23 usou coleta paralela a cada ~3 s.

## Rodada 23 - resultado por trilha (commit e push somente com resultado OK)
| Trilha | Descricao | Resultado |
|---|---|---|
| T2 | Posicionamento: padrao, nodeAffinity, podAffinity, podAntiAffinity e topologySpread, 2 replicas fixas (KEDA), perfil medium | PARCIAL |
| T3 | Escalabilidade HPA (KEDA): base, limiar de fila pela metade, 1 e 2 replicas fixas, perfil medium | OK commit b343dcb 04_resultado/reports/t3-hpa-20261204T1444Z |
| T4 | Recursos do consumidor: requests/limits original, baixo, medio e alto x KEDA e KSE Greedy, perfil medium | PARCIAL |
| T1 | Robustez: low e medium reais, KEDA x KSE Greedy x KSE Refine, 10 repeticoes aleatorizadas | OK commit d4a6b4c 04_resultado/reports/t1-robustez-20261204T1657Z |
| T5 | Bacterias: trechos de 40 kb de E. coli K-12 x Salmonella LT2, 3 estrategias, perfil low | OK commit b0976f4 04_resultado/reports/t5-bacterias-20261204T1717Z |
| T6 | Sintese das trilhas aprovadas: IC95, custo por requisicao e distribuicao por no | OK commit e5ea9fa 04_resultado/reports/t6-sintese-20261204T1718Z |

Relatorios em 04_resultado/reports/ (RESUMO.md, resumo.csv, testes.csv, runs_detalhe.csv e AMBIENTE.md em cada pasta). Rodadas anteriores: execucao-sandbox-*, real-low-* e real-medium-*.

## Pendente para o trabalho (nao automatizavel)
Revisao bibliografica (pelo menos 3 artigos), redacao final das hipoteses e discussao dos resultados.
