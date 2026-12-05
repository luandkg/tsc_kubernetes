# Ambiente e metodo - trilha T2 (rodada 24)

- Trilha: Posicionamento: padrao, nodeAffinity, podAffinity, podAntiAffinity e topologySpread, 2 replicas fixas (KEDA), perfil medium
- Hipotese avaliada: H2: com 2 replicas fixas, o posicionamento nao reduz a latencia, pois os nos compartilham CPU.
- Host srvubnt (kernel 7.0.0-34-generic), compartilhado; Docker-in-Docker tsc-sandbox com 4 CPUs e 3,5 GiB; cluster kind de 3 nos recriado do zero para esta trilha.
- 1 execucao de aquecimento por cenario/estrategia, descartada (aquecimento_descartado.txt); repeticoes em ordem aleatorizada com semente fixa.
- Cenarios aplicados por patch e reaplicados por envoltorio do kubectl (cenarios_aplicados.log); cada execucao validada contra a configuracao pretendida.
- Coleta paralela a cada ~3 s (amostras.csv): replicas, pods por no, CPU/memoria de consumidores e nos.
- Estatistica: media, desvio-padrao, IC95 bootstrap e teste de permutacao contra o baseline (RESUMO.md, resumo.csv, testes.csv).
- Custo: estimativa por preco de referencia AWS Fargate Linux/x86 US East (US$ 0,04048/vCPU-h; US$ 0,004445/GB-h); nao e custo faturado.

## Ameacas a validade
- Os nos kind compartilham os mesmos 4 CPUs: posicionamento mede contencao e agendamento, nao hardware distinto.
- Host compartilhado com outras aplicacoes; carga externa nao controlada.
- Testes sem correcao para comparacoes multiplas.
