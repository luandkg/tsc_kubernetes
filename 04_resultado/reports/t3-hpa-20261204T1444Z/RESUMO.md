# Resumo da análise

Semente: 23. IC95: bootstrap percentil (5000 reamostragens) da média. Testes: permutação bicaudal da diferença de médias (5000 permutações) contra o baseline.
Custo: réplica·s prontas × (vCPU × preço vCPU-h + GB × preço GB-h) / 3600; base = requests do consumidor, ou uso medido quando não há requests (coluna base_custo). Preço de referência: AWS Fargate, Linux/x86, US East (N. Virginia), sob demanda: US$ 0,04048/vCPU-h e US$ 0,004445/GB-h.

| Perfil | Cenário | Estratégia | n | Vazão req/s [IC95] | Latência média s | p95 s | Fila s | Execução s | Réplicas | Reação s | Provisão s | CPU consumidor m | Conc. máx. nó | US$/req |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| medium | agressiva | keda | 5 | 0.8044 [0.7522; 0.8355] | 16.12 | 21.28 | 5.889 | 10.23 | 1.667 | 9.689 | 15.22 | 3101 | 0.911 | 1.55e-05 |
| medium | base | keda | 5 | 0.8368 [0.774; 0.8878] | 14.66 | 20.61 | 5.681 | 8.978 | 1.257 | 18.46 | 4.704 | 2796 | 0.9627 | 1.22e-05 |
| medium | fixa1 | keda | 5 | 0.8308 [0.7666; 0.8792] | 15.37 | 20.3 | 6.055 | 9.318 | 1 | — | — | 3099 | 1 | 1.231e-05 |
| medium | fixa2 | keda | 5 | 0.8641 [0.8015; 0.9267] | 17.5 | 20.1 | 1.453 | 16.04 | 1.92 | 1.812 | 10.5 | 2925 | 0.54 | 2.003e-05 |

## Diferenças com p < 0,05 (13 de 37 testes; sem correção para comparações múltiplas)

- medium/agressiva/keda vs medium/base/keda: avg_latency_seconds 16.12 vs 14.66 (9.937%, p=0.0142)
- medium/agressiva/keda vs medium/base/keda: avg_execution_seconds 10.23 vs 8.978 (13.91%, p=0.0078)
- medium/agressiva/keda vs medium/base/keda: reacao_s 9.689 vs 18.46 (-47.51%, p=0.0434)
- medium/fixa1/keda vs medium/base/keda: replicas_ready_media 1 vs 1.257 (-20.45%, p=0.0482)
- medium/fixa2/keda vs medium/base/keda: avg_latency_seconds 17.5 vs 14.66 (19.35%, p=0.0072)
- medium/fixa2/keda vs medium/base/keda: avg_queue_seconds 1.453 vs 5.681 (-74.43%, p=0.0092)
- medium/fixa2/keda vs medium/base/keda: avg_execution_seconds 16.04 vs 8.978 (78.69%, p=0.0078)
- medium/fixa2/keda vs medium/base/keda: replicas_ready_media 1.92 vs 1.257 (52.73%, p=0.0068)
- medium/fixa2/keda vs medium/base/keda: mem_consumidor_mi 176.4 vs 84.6 (108.5%, p=0.0068)
- medium/fixa2/keda vs medium/base/keda: concentracao_max_no 0.54 vs 0.9627 (-43.91%, p=0.0082)
- medium/fixa2/keda vs medium/base/keda: nos_distintos 1.92 vs 1.095 (75.3%, p=0.0080)
- medium/fixa2/keda vs medium/base/keda: vcpu_h 0.009799 vs 0.005983 (63.78%, p=0.0090)
- medium/fixa2/keda vs medium/base/keda: custo_usd_por_req 2.003e-05 vs 1.22e-05 (64.19%, p=0.0068)
