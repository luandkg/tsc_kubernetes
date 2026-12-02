# Objetivos do Projeto

## Parte 1 — Construção da aplicação

### Aplicação

Criar uma aplicação que atenda requisições HTTP para:

- Submeter uma comparação.
- Consultar a lista de comparações.
- Consultar o status de uma comparação.

A aplicação deverá se integrar ao aplicativo de linha de comando
`masa-openmp`, desenvolvido em C++.

### Banco de dados

Utilizar SQLite para armazenar os pedidos de comparação de sequências.

### Workers

A aplicação terá 10 workers responsáveis por:

1. Obter tarefas pendentes no banco de dados.
2. Executar a comparação por meio do `masa-openmp`.
3. Atualizar o status da tarefa no banco ao concluir ou falhar.

Como o `masa-openmp` executa uma comparação por vez e utiliza, por padrão,
todo o diretório `work.tmp`, cada comparação deverá ser processada em seu
próprio workspace.

O workspace poderá ser identificado por UUIDv7. Seu caminho deverá ser
registrado em uma coluna da tabela de comparações no momento da execução.

### Armazenamento das sequências

Como os dados das sequências podem ser grandes, cada sequência deverá ser
salva em um arquivo separado.

O caminho do arquivo deverá ser registrado na tabela de comparações, permitindo
que a aplicação consumidora leia o conteúdo diretamente e que o aplicativo
`masa-openmp` receba os caminhos das sequências.

### Componentes Kubernetes

Toda a aplicação deverá possuir arquivos YAML para implantação no Kubernetes,
incluindo os componentes descritos a seguir.

#### Aplicação consumidora

Aplicação responsável por:

- Ler tarefas pendentes no banco SQLite.
- Distribuir as tarefas aos workers.
- Executar o `masa-openmp`.
- Atualizar o status das comparações.

#### Aplicação produtora

Portal web responsável por atender as requisições HTTP relacionadas às
comparações.

### Endpoint de saúde

Opcionalmente, o worker poderá expor o endpoint `/health` para informar se está:

- Executando uma comparação; ou
- Livre para receber outra comparação.

---

## Parte 2 — Projeto comparativo

### Experimento 1

Adaptar o projeto para realizar balanceamento com o framework
**Kubernetes Scheduling Extension (KSE)**.

### Experimento 2

Adaptar o projeto para realizar balanceamento com o framework
**AdaptScale / KEDA**.

---

## Parte 3 — Relatório de métricas

Produzir um relatório comparando os dois experimentos com base em métricas
como:

- Tempo de execução.
- Tempo de espera na fila.
- Latência das requisições.
- Vazão de comparações.
- Uso de CPU.
- Uso de memória.
- Número de réplicas.
- Distribuição das cargas entre os nós.
- Quantidade de falhas e tentativas.

---

## Endpoints

Os endpoints da aplicação deverão utilizar os nomes abaixo.

| Endpoint | Método | Descrição |
| --- | --- | --- |
| `/comparison_publish` | `POST` | Submete uma nova comparação de sequências. |
| `/comparisons_list` | `GET` | Lista as comparações com paginação. |
| `/comparisons_pending` | `GET` | Lista até 50 comparações pendentes. |
| `/comparisons_running` | `GET` | Lista as comparações em execução em todos os workers. |
| `/comparisons_ready` | `GET` | Retorna a comparação finalizada com sucesso mais recente. |

### Paginação

O endpoint `/comparisons_list` deverá receber o número da página e retornar:

- Os itens da página solicitada.
- O tamanho da página, fixado em 50 comparações.
- O número total de comparações.
- O número total de páginas.

### Consultas auxiliares

- `/comparisons_pending` deverá retornar até 50 comparações pendentes e o
  número total de comparações pendentes.
- `/comparisons_running` deverá retornar todas as comparações em execução nos
  workers.
- `/comparisons_ready` deverá retornar a última comparação finalizada com
  sucesso ou `null` caso nenhuma esteja disponível.

---

## Integração para os experimentos

Os controladores KSE e KEDA deverão ser integrados ao ambiente Kubernetes
isolado antes da execução dos experimentos.

Após confirmar que não existem trabalhos ativos ou pendentes:

1. Atualizar os containers da aplicação.
2. Reiniciar a aplicação consumidora.
3. Validar o estado dos Pods e dos serviços.
4. Executar os testes de armazenamento compartilhado.
5. Executar o armazenamento e a recuperação das tarefas.
6. Executar separadamente os experimentos com KSE e KEDA.
