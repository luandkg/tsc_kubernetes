# Resumo da análise

Semente: 23. IC95: bootstrap percentil (5000 reamostragens) da média. Testes: permutação bicaudal da diferença de médias (5000 permutações) contra o baseline.
Custo: réplica·s prontas × (vCPU × preço vCPU-h + GB × preço GB-h) / 3600; base = requests do consumidor, ou uso medido quando não há requests (coluna base_custo). Preço de referência: AWS Fargate, Linux/x86, US East (N. Virginia), sob demanda: US$ 0,04048/vCPU-h e US$ 0,004445/GB-h.

| Perfil | Cenário | Estratégia | n | Vazão req/s [IC95] | Latência média s | p95 s | Fila s | Execução s | Réplicas | Reação s | Provisão s | CPU consumidor m | Conc. máx. nó | US$/req |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| medium | antiaffinity | keda | 5 | 0.8372 [0.7672; 0.8774] | 15.69 | 21.05 | 5.919 | 9.773 | 1 | 0.2552 | — | 1228 | 1 | 1.098e-05 |
| medium | nodeaffinity | keda | 5 | 0.945 [0.9206; 0.9665] | 16.04 | 17.84 | 1.443 | 14.6 | 1.96 | 0.6937 | 1.069 | 2731 | 1 | 2.146e-05 |
| medium | padrao | keda | 5 | 0.9077 [0.8629; 0.945] | 16.11 | 18.49 | 1.217 | 14.89 | 1.9 | — | — | 3258 | 0.55 | 1.795e-05 |
| medium | podaffinity | keda | 5 | 0.9475 [0.9189; 0.9776] | 15.5 | 17.6 | 1.478 | 14.02 | 1.8 | 0.6309 | 6.656 | 2851 | 1 | 1.799e-05 |
| medium | spread | keda | 5 | 0.9162 [0.824; 1.016] | 17.69 | 19.29 | 1.021 | 16.67 | 2 | 1.926 | 0 | 2805 | 0.5 | 2.059e-05 |

## Diferenças com p < 0,05 (14 de 48 testes; sem correção para comparações múltiplas)

- medium/antiaffinity/keda vs medium/padrao/keda: p95_latency_seconds 21.05 vs 18.49 (13.85%, p=0.0390)
- medium/antiaffinity/keda vs medium/padrao/keda: avg_queue_seconds 5.919 vs 1.217 (386.2%, p=0.0102)
- medium/antiaffinity/keda vs medium/padrao/keda: avg_execution_seconds 9.773 vs 14.89 (-34.38%, p=0.0076)
- medium/antiaffinity/keda vs medium/padrao/keda: replicas_ready_media 1 vs 1.9 (-47.37%, p=0.0082)
- medium/antiaffinity/keda vs medium/padrao/keda: cpu_consumidor_m 1228 vs 3258 (-62.31%, p=0.0088)
- medium/antiaffinity/keda vs medium/padrao/keda: mem_consumidor_mi 66.23 vs 156.8 (-57.76%, p=0.0080)
- medium/antiaffinity/keda vs medium/padrao/keda: concentracao_max_no 1 vs 0.55 (81.82%, p=0.0072)
- medium/antiaffinity/keda vs medium/padrao/keda: nos_distintos 1 vs 1.9 (-47.37%, p=0.0062)
- medium/antiaffinity/keda vs medium/padrao/keda: vcpu_h 0.005385 vs 0.008789 (-38.73%, p=0.0158)
- medium/antiaffinity/keda vs medium/padrao/keda: custo_usd_por_req 1.098e-05 vs 1.795e-05 (-38.84%, p=0.0144)
- medium/nodeaffinity/keda vs medium/padrao/keda: concentracao_max_no 1 vs 0.55 (81.82%, p=0.0090)
- medium/nodeaffinity/keda vs medium/padrao/keda: nos_distintos 1 vs 1.9 (-47.37%, p=0.0068)
- medium/podaffinity/keda vs medium/padrao/keda: concentracao_max_no 1 vs 0.55 (81.82%, p=0.0068)
- medium/podaffinity/keda vs medium/padrao/keda: nos_distintos 1 vs 1.9 (-47.37%, p=0.0092)
