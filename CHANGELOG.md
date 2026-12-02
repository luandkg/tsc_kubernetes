# Changelog

Todas as mudanças relevantes deste projeto são registradas neste arquivo.

## 2026-12-01 — Operação dos experimentos e documentação

### Aplicação experimental

- Implementada a documentação operacional em português para preparação do
  ambiente, instalação do cluster, execução dos perfis e consulta dos
  resultados.
- Configurado o cluster local `kind-tsc-local` com três nós.
- Instalados o Metrics Server, o KEDA, o Prometheus e os componentes da
  aplicação MASA.
- Corrigida a porta HTTPS e os endpoints do Metrics Server.
- Aplicado o `ScaledObject` de KEDA para CPU e fila de comparações.
- Executado e registrado o teste baixo com KSE e KEDA:
  - 5 comparações por estratégia;
  - todas as comparações concluídas com sucesso.
- Executado e registrado o teste médio com KSE e KEDA:
  - 20 comparações por estratégia;
  - todas as comparações concluídas com sucesso.
- Gerados os relatórios comparativos dos perfis baixo e médio.
- Iniciado o teste alto com KSE, usando `GreedyLB`, métrica de CPU e 50
  comparações de 1.048.577 bases por sequência.

### Repositório

- Adicionadas regras para ignorar resultados e relatórios gerados em
  `04_resultado/runs/` e `04_resultado/reports/`.
- Mantidas as fontes dos runners em `02_kubernetes/run/` fora das regras de
  exclusão.
- Formulado o [arquivo de objetivos](objetivo.md) em Markdown com seções,
  listas e tabela de endpoints.

## 2026-11-27 — Apresentação e documentação técnica

### Documentação

- Adicionado o README principal do projeto.
- Adicionada a apresentação em Markdown dos artigos selecionados.
- Incluído o arquivo da apresentação em PowerPoint.
- Vinculadas as etapas de preparação, execução e análise aos READMEs dos
  diretórios da aplicação, do Kubernetes e dos experimentos.

### Arquitetura documentada

- Registrada a separação entre aplicação produtora e consumidora.
- Documentados os workspaces individuais, os arquivos FASTA e os artefatos
  gerados por comparação.
- Registradas as limitações do AdaptScale/KEDA adaptado e do KSE local.

## 2026-11-26 — Implementação da aplicação MASA

### Aplicação produtora

- Implementada a API HTTP do portal MASA.
- Criado o endpoint `POST /comparison_publish`.
- Criados os endpoints paginados e auxiliares de consulta:
  - `/comparisons_list`;
  - `/comparisons_pending`;
  - `/comparisons_running`;
  - `/comparisons_ready`.
- Implementado o endpoint `/metrics` para Prometheus.
- Implementada a gravação das sequências em arquivos FASTA por comparação.

### Aplicação consumidora

- Implementado o consumidor SQLite com até 10 workers.
- Implementado o processamento pelo binário `masa-openmp`.
- Criado um workspace UUIDv7 por comparação.
- Implementadas a retenção de stdout, stderr e manifesto dos resultados.
- Implementada a recuperação de tentativas por meio de locks por workspace.

### Docker e Kubernetes

- Criados os Dockerfiles da aplicação produtora e consumidora.
- Criado o ambiente Docker Compose.
- Criados os manifests Kubernetes de namespaces, serviços, configurações,
  armazenamento e deployments.
- Configurado o armazenamento compartilhado por `hostPath` nos nós locais.

### Integração Kubernetes

- Criado o ambiente isolado com kind e três nós.
- Implementado o setup automatizado do cluster.
- Integrado o KSE original adaptado, com as políticas `GreedyLB` e `RefineLB`.
- Implementada a integração inicial de KEDA com métricas de CPU e fila.
- Criados os scripts de troca entre KSE e KEDA.

### Testes e análise

- Implementados testes de endpoints da aplicação.
- Implementados testes de recuperação, armazenamento e troca de experimento.
- Implementado o runner de perfis baixo, médio e alto.
- Implementado o coletor de comparações e workspaces.
- Implementada a geração de métricas agregadas e por trabalho.
- Implementada a comparação automática entre execuções KSE e KEDA.
- Adicionada a geração de relatórios CSV e JSON.

## 2026-11-25 — Estruturação do projeto

### Inicialização

- Inicializado o repositório do projeto.
- Criada a estrutura inicial das partes da aplicação, documentação,
  experimentos e resultados.
- Definido o uso do MASA-OpenMP como carga de trabalho.
- Preparada a organização dos diretórios:
  - `01_aplicacoes`;
  - `02_kubernetes`;
  - `03_experimentos`;
  - `04_resultado`;
  - `00_docs`.

## 2026-11-24 — Planejamento acadêmico

### Proposta

- Definido o tema de comparação de frameworks de orquestração Kubernetes.
- Registradas as abordagens complementares KSE e AdaptScale/KEDA.
- Definida a questão de pesquisa sobre desempenho, estabilidade e eficiência
  de recursos.
- Registradas as hipóteses principais e secundárias.
- Documentado o MASA-OpenMP como carga computacional adicional.
- Definidas as métricas esperadas:
  - latência;
  - vazão;
  - tempo de fila;
  - tempo de execução;
  - uso de CPU;
  - uso de memória;
  - número de réplicas;
  - distribuição entre nós;
  - falhas e tentativas.
