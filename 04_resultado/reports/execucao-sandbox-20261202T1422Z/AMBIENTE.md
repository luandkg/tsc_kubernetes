# Ambiente da execução execucao-sandbox-20261202T1422Z

- Host srvubnt (kernel 7.0.0-34-generic), compartilhado com outras aplicações.
- Isolamento: Docker-in-Docker `tsc-sandbox`, limitado a 4 CPUs e 3,5 GiB, sem swap adicional.
- Cluster: kind com os nós dentro do sandbox; todos dividem os mesmos 4 CPUs e 3,5 GiB.
- Carga: perfil `low`, sequências sintéticas.
- Estratégias: KSE GreedyLB, KSE RefineLB e KEDA; 5 repetições intercaladas; 15 runs coletados.
- Resultado da rodada: RODADA_FIM nome=EXECUCAO resultado=OK.

## Limitações
- Os nós kind não são máquinas independentes.
- Sequências sintéticas; não representam espécies reais.
- Perfis `medium` e `high` não executados por limite de memória.
- Estatística descritiva; não há teste de significância.
