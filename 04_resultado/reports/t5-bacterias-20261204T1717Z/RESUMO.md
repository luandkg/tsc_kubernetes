# Resumo da análise

Semente: 23. IC95: bootstrap percentil (5000 reamostragens) da média. Testes: permutação bicaudal da diferença de médias (5000 permutações) contra o baseline.
Custo: réplica·s prontas × (vCPU × preço vCPU-h + GB × preço GB-h) / 3600; base = requests do consumidor, ou uso medido quando não há requests (coluna base_custo). Preço de referência: AWS Fargate, Linux/x86, US East (N. Virginia), sob demanda: US$ 0,04048/vCPU-h e US$ 0,004445/GB-h.

| Perfil | Cenário | Estratégia | n | Vazão req/s [IC95] | Latência média s | p95 s | Fila s | Execução s | Réplicas | Reação s | Provisão s | CPU consumidor m | Conc. máx. nó | US$/req |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| low-bacteria | bacteria | greedy | 5 | 0.4758 [0.4736; 0.4775] | 8.247 | 8.299 | 0.9574 | 7.289 | 2 | — | — | — | 0.5 | — |
| low-bacteria | bacteria | keda | 5 | 0.4748 [0.4717; 0.478] | 7.704 | 7.734 | 0.9535 | 6.75 | 1 | 0.8771 | 0 | — | 1 | — |
| low-bacteria | bacteria | refine | 5 | 0.4748 [0.472; 0.4774] | 8.627 | 8.698 | 1.25 | 7.377 | 2 | — | — | — | 0.5 | — |

## Diferenças com p < 0,05 (8 de 16 testes; sem correção para comparações múltiplas)

- low-bacteria/bacteria/greedy vs low-bacteria/bacteria/keda: replicas_ready_media 2 vs 1 (100%, p=0.0066)
- low-bacteria/bacteria/greedy vs low-bacteria/bacteria/keda: concentracao_max_no 0.5 vs 1 (-50%, p=0.0090)
- low-bacteria/bacteria/greedy vs low-bacteria/bacteria/keda: nos_distintos 2 vs 1 (100%, p=0.0070)
- low-bacteria/bacteria/refine vs low-bacteria/bacteria/keda: avg_latency_seconds 8.627 vs 7.704 (11.98%, p=0.0214)
- low-bacteria/bacteria/refine vs low-bacteria/bacteria/keda: p95_latency_seconds 8.698 vs 7.734 (12.47%, p=0.0156)
- low-bacteria/bacteria/refine vs low-bacteria/bacteria/keda: replicas_ready_media 2 vs 1 (100%, p=0.0084)
- low-bacteria/bacteria/refine vs low-bacteria/bacteria/keda: concentracao_max_no 0.5 vs 1 (-50%, p=0.0078)
- low-bacteria/bacteria/refine vs low-bacteria/bacteria/keda: nos_distintos 2 vs 1 (100%, p=0.0090)
