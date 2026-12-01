

-------------- PARTE 1
Construção da aplicação

Aplicação : Uma palicação que atendenda requisões http para submeter uma omparação, consultar a alista de comparações, obter o status de uma aompcração
a aplicaçao deverá se integrar com a aplicação cli em c++ de linha de comando, quero um banco de dados sqlite onde os pedidos de comparação de sequencias são inseridos
Tenho 10 workers da aplicação cli que ficam obtendo os trabados que estão pedendentes no banco e realizando o processo ao terminar muda o status da tarefa no banco

Como a aplicação só executa uma comparação de sequencias por vez e tudo na mesma pasta work.tmp, o ideial é que a pasta work.tmp vire uma para de workspace e que cada comparação seja feita em uma pasta de projeto dentro de work.tmp, então cada pasta pode receber um nome utilizando UUIDv7 e o local da pasta ser mapeado em uma coluna no banco de dados quando a tarefa comecar a ser executada

quero tudo com kubernetes yaml para subir a aplicação

A aplicação cli é masa-openmp

quero uma aplicação consumidora - essa será a aplicação que consume os tarefas no banco e vai distribuindo na aplicação cli,
quero uma aplicação produtora - essa será o portal web de atendimento das requisições

acredito que seja interessante que exista uyma thread na aplicação cli que processa a comparação com um endpoiunt /health dizendo se está executando uma comparação ou livre para receber outra comparação

como os dados de cada sequencia são grandes, acredito que seja interessante ter uma pasta onde os dados de cada sequencia são salvados em arquivo e o caminho do arquivo é salvo na tabela, assim facilita a armazenagem dos dados e possibilita o consumo do arquiovo pela aplicação cli

-------------- PARTE 2

Projeto comparando

quero dois experimentos

experimento 1 - utilizar o projeto com e adaptar para balanceamento com KDS

experimento 2 - utilizar o projeto e adapatar para balanceamento com KESA


-------------- PARTE 3

Relatorio de métricas compaando os dois experimentos



----- Endpoints

altere os endpoints

/comparison_publish -> submete uma comparação
/comparisons_list -> lista as comparações, precisa solicitar o id da página, essa é uma consulta paginada, sempre retorna tbm o tamanho do página de 50, e quantas páginas existem
/comparisons_pending -> lista até 50 comparações pendentes, retorna tbm o numero de comparações pendentes
/comparisons_running -> lista as comparações que estão em execução em todos os workers
/comparisons_ready -> retorna a ultima comparação finalizada mais recentemente


------ Integração para Experimentos

Ainda falta integrar o KSE e validar o KEDA no Kubernetes, que continua inacessível. Os containers em execução não foram reiniciados; após garantir que não há trabalhos ativos, atualize-os com: