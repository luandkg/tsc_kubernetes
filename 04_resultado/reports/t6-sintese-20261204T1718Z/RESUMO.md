# Resumo da análise

Semente: 1. IC95: bootstrap percentil (5000 reamostragens) da média. Testes: permutação bicaudal da diferença de médias (5000 permutações) contra o baseline.
Custo: réplica·s prontas × (vCPU × preço vCPU-h + GB × preço GB-h) / 3600; base = requests do consumidor, ou uso medido quando não há requests (coluna base_custo). Preço de referência: AWS Fargate, Linux/x86, US East (N. Virginia), sob demanda: US$ 0,04048/vCPU-h e US$ 0,004445/GB-h.

| Perfil | Cenário | Estratégia | n | Vazão req/s [IC95] | Latência média s | p95 s | Fila s | Execução s | Réplicas | Reação s | Provisão s | CPU consumidor m | Conc. máx. nó | US$/req |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| low | T1:padrao | greedy | 10 | 0.9171 [0.9097; 0.9216] | 1.425 | 1.464 | 1.052 | 0.3733 | 2 | — | — | — | 0.5 | — |
| low | T1:padrao | keda | 10 | 0.9221 [0.9144; 0.9266] | 1.42 | 1.456 | 1.066 | 0.3545 | 1 | 0.6891 | 0 | — | 1 | — |
| low | T1:padrao | refine | 10 | 0.9052 [0.8819; 0.92] | 1.226 | 1.256 | 0.8486 | 0.3773 | 2 | — | — | — | 0.5 | — |
| low-bacteria | T5:bacteria | greedy | 5 | 0.4758 [0.4736; 0.4775] | 8.247 | 8.299 | 0.9574 | 7.289 | 2 | — | — | — | 0.5 | — |
| low-bacteria | T5:bacteria | keda | 5 | 0.4748 [0.4717; 0.478] | 7.704 | 7.734 | 0.9535 | 6.75 | 1 | 0.8771 | 0 | — | 1 | — |
| low-bacteria | T5:bacteria | refine | 5 | 0.4748 [0.4722; 0.4774] | 8.627 | 8.698 | 1.25 | 7.377 | 2 | — | — | — | 0.5 | — |
| medium | T1:padrao | greedy | 10 | 0.6378 [0.611; 0.6671] | 21.77 | 25.64 | 1.388 | 20.38 | 2 | — | — | 1926 | 0.5 | 3.206e-05 |
| medium | T1:padrao | keda | 10 | 0.5292 [0.5085; 0.5477] | 25.55 | 36.11 | 9.337 | 16.22 | 1.248 | 13.03 | 19.9 | 2901 | 0.9367 | 2.133e-05 |
| medium | T1:padrao | refine | 10 | 0.6784 [0.6099; 0.7453] | 21.17 | 24.82 | 1.296 | 19.88 | 2 | — | — | 1991 | 0.5 | 3.064e-05 |
| medium | T3:agressiva | keda | 5 | 0.8044 [0.7522; 0.8355] | 16.12 | 21.28 | 5.889 | 10.23 | 1.667 | 9.689 | 15.22 | 3101 | 0.911 | 1.55e-05 |
| medium | T3:base | keda | 5 | 0.8368 [0.7687; 0.8867] | 14.66 | 20.61 | 5.681 | 8.978 | 1.257 | 18.46 | 4.704 | 2796 | 0.9627 | 1.22e-05 |
| medium | T3:fixa1 | keda | 5 | 0.8308 [0.7693; 0.8792] | 15.37 | 20.3 | 6.055 | 9.318 | 1 | — | — | 3099 | 1 | 1.231e-05 |
| medium | T3:fixa2 | keda | 5 | 0.8641 [0.8015; 0.9267] | 17.5 | 20.1 | 1.453 | 16.04 | 1.92 | 1.812 | 10.5 | 2925 | 0.54 | 2.003e-05 |

## Diferenças com p < 0,05 (0 de 0 testes; sem correção para comparações múltiplas)

