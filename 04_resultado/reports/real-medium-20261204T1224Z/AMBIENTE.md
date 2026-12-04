# Ambiente da execução real-medium-20261204T1224Z

- Host srvubnt (kernel 7.0.0-34-generic), compartilhado com outras aplicações.
- Docker-in-Docker `tsc-sandbox`: 4 CPUs e 3,5 GiB, sem swap adicional.
- Cluster kind de 3 nós dentro do sandbox; os nós dividem os mesmos recursos.
- Perfil `medium`, sequências reais do NCBI (ver `02_kubernetes/run/sequencias/MANIFESTO_SEQUENCIAS.md` e o campo `sequences` de cada `run_info.json`).
- Estratégias: KSE GreedyLB, KSE RefineLB e KEDA; 5 repetições intercaladas; 15 runs.
- Metrics API (kubectl top) durante a rodada: disponivel_apos_correcao_de_porta.
- `recursos_nos.csv`: CPU e memória de cada nó kind a cada 15 s (docker stats), independente da Metrics API; cobre a rodada inteira (low e medium).

## Limitações
- Os nós kind não são máquinas independentes.
- `sequence_length` registra o maior dos dois tamanhos; os dois estão em `sequence_lengths_bases`.
- Estatística descritiva; não há teste de significância.
