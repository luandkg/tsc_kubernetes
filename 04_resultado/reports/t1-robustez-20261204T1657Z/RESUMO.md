# Resumo da análise

Semente: 23. IC95: bootstrap percentil (5000 reamostragens) da média. Testes: permutação bicaudal da diferença de médias (5000 permutações) contra o baseline.
Custo: réplica·s prontas × (vCPU × preço vCPU-h + GB × preço GB-h) / 3600; base = requests do consumidor, ou uso medido quando não há requests (coluna base_custo). Preço de referência: AWS Fargate, Linux/x86, US East (N. Virginia), sob demanda: US$ 0,04048/vCPU-h e US$ 0,004445/GB-h.

| Perfil | Cenário | Estratégia | n | Vazão req/s [IC95] | Latência média s | p95 s | Fila s | Execução s | Réplicas | Reação s | Provisão s | CPU consumidor m | Conc. máx. nó | US$/req |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| low | padrao | greedy | 10 | 0.9171 [0.9103; 0.9217] | 1.425 | 1.464 | 1.052 | 0.3733 | 2 | — | — | — | 0.5 | — |
| low | padrao | keda | 10 | 0.9221 [0.9145; 0.9267] | 1.42 | 1.456 | 1.066 | 0.3545 | 1 | 0.6891 | 0 | — | 1 | — |
| low | padrao | refine | 10 | 0.9052 [0.8839; 0.9199] | 1.226 | 1.256 | 0.8486 | 0.3773 | 2 | — | — | — | 0.5 | — |
| medium | padrao | greedy | 10 | 0.6378 [0.6118; 0.6681] | 21.77 | 25.64 | 1.388 | 20.38 | 2 | — | — | 1926 | 0.5 | 3.206e-05 |
| medium | padrao | keda | 10 | 0.5292 [0.5087; 0.548] | 25.55 | 36.11 | 9.337 | 16.22 | 1.248 | 13.03 | 19.9 | 2901 | 0.9367 | 2.133e-05 |
| medium | padrao | refine | 10 | 0.6784 [0.6114; 0.7486] | 21.17 | 24.82 | 1.296 | 19.88 | 2 | — | — | 1991 | 0.5 | 3.064e-05 |

## Diferenças com p < 0,05 (28 de 40 testes; sem correção para comparações múltiplas)

- low/padrao/greedy vs low/padrao/keda: replicas_ready_media 2 vs 1 (100%, p=0.0002)
- low/padrao/greedy vs low/padrao/keda: concentracao_max_no 0.5 vs 1 (-50%, p=0.0002)
- low/padrao/greedy vs low/padrao/keda: nos_distintos 2 vs 1 (100%, p=0.0002)
- low/padrao/refine vs low/padrao/keda: replicas_ready_media 2 vs 1 (100%, p=0.0002)
- low/padrao/refine vs low/padrao/keda: concentracao_max_no 0.5 vs 1 (-50%, p=0.0002)
- low/padrao/refine vs low/padrao/keda: nos_distintos 2 vs 1 (100%, p=0.0002)
- medium/padrao/greedy vs medium/padrao/keda: throughput 0.6378 vs 0.5292 (20.53%, p=0.0002)
- medium/padrao/greedy vs medium/padrao/keda: avg_latency_seconds 21.77 vs 25.55 (-14.8%, p=0.0030)
- medium/padrao/greedy vs medium/padrao/keda: p95_latency_seconds 25.64 vs 36.11 (-29.01%, p=0.0002)
- medium/padrao/greedy vs medium/padrao/keda: avg_queue_seconds 1.388 vs 9.337 (-85.14%, p=0.0002)
- medium/padrao/greedy vs medium/padrao/keda: avg_execution_seconds 20.38 vs 16.22 (25.71%, p=0.0002)
- medium/padrao/greedy vs medium/padrao/keda: replicas_ready_media 2 vs 1.248 (60.31%, p=0.0004)
- medium/padrao/greedy vs medium/padrao/keda: cpu_consumidor_m 1926 vs 2901 (-33.59%, p=0.0006)
- medium/padrao/greedy vs medium/padrao/keda: concentracao_max_no 0.5 vs 0.9367 (-46.62%, p=0.0002)
- medium/padrao/greedy vs medium/padrao/keda: nos_distintos 2 vs 1.132 (76.66%, p=0.0002)
- medium/padrao/greedy vs medium/padrao/keda: vcpu_h 0.01573 vs 0.01044 (50.71%, p=0.0012)
- medium/padrao/greedy vs medium/padrao/keda: custo_usd_por_req 3.206e-05 vs 2.133e-05 (50.28%, p=0.0006)
- medium/padrao/refine vs medium/padrao/keda: throughput 0.6784 vs 0.5292 (28.2%, p=0.0006)
- medium/padrao/refine vs medium/padrao/keda: avg_latency_seconds 21.17 vs 25.55 (-17.14%, p=0.0110)
- medium/padrao/refine vs medium/padrao/keda: p95_latency_seconds 24.82 vs 36.11 (-31.28%, p=0.0002)
- medium/padrao/refine vs medium/padrao/keda: avg_queue_seconds 1.296 vs 9.337 (-86.12%, p=0.0002)
- medium/padrao/refine vs medium/padrao/keda: avg_execution_seconds 19.88 vs 16.22 (22.58%, p=0.0070)
- medium/padrao/refine vs medium/padrao/keda: replicas_ready_media 2 vs 1.248 (60.31%, p=0.0002)
- medium/padrao/refine vs medium/padrao/keda: cpu_consumidor_m 1991 vs 2901 (-31.38%, p=0.0020)
- medium/padrao/refine vs medium/padrao/keda: concentracao_max_no 0.5 vs 0.9367 (-46.62%, p=0.0002)
- medium/padrao/refine vs medium/padrao/keda: nos_distintos 2 vs 1.132 (76.66%, p=0.0002)
- medium/padrao/refine vs medium/padrao/keda: vcpu_h 0.01504 vs 0.01044 (44.05%, p=0.0068)
- medium/padrao/refine vs medium/padrao/keda: custo_usd_por_req 3.064e-05 vs 2.133e-05 (43.65%, p=0.0074)
