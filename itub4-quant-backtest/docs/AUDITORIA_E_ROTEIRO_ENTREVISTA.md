# Auditoria do projeto e roteiro para entrevista

## Diagnóstico em uma frase

O código original era um bom primeiro protótipo, mas o desenho do experimento
permitia **overfitting**: ele escolhia os melhores parâmetros e media o
sucesso no mesmo período de 2021 a 2024.

## Problemas encontrados na versão original

### 1. Otimização e avaliação na mesma amostra

O grid search maximizava o Sharpe em 2021–2024 e depois apresentava as
estatísticas desse mesmo período. Isso responde “qual combinação teria sido
melhor se eu já soubesse o futuro?”, não “a regra funciona fora da amostra?”.

Na reimplementação auditável, a melhor combinação dentro da amostra inteira
retornou cerca de **5,01%**, com Sharpe aproximado de **0,38**, mas fez apenas
**2 operações** e ficou exposta em cerca de **2,9%** dos pregões. Um Sharpe
baseado em tão poucos trades é frágil.

### 2. Pouquíssimas operações

A condição de entrada é restritiva: preço abaixo da banda inferior e, ao
mesmo tempo, acima de uma SMA de 100 a 200 dias. Isso gera poucos sinais.
Poucos sinais significam:

- estimativas muito sensíveis a um trade;
- baixa exposição e alto custo de oportunidade;
- dificuldade para separar habilidade da regra de sorte.

### 3. Ausência de benchmark econômico claro

Reduzir drawdown ficando em caixa não basta. É preciso comparar com comprar e
segurar o ativo e, no Brasil, também considerar o rendimento do caixa em uma
aplicação próxima ao CDI.

No teste principal revisado, a estratégia retornou **-0,60%**, enquanto o
buy and hold retornou **40,90%**. O drawdown menor veio principalmente de
ficar fora do mercado.

### 4. Indicadores sem aquecimento

A SMA de até 200 dias começava a ser calculada no início de 2021. Assim, parte
do primeiro ano não tinha indicador completo. A revisão baixa dados desde
2020 apenas para aquecer os indicadores.

### 5. Dependências frágeis

O projeto dependia de nomes de colunas gerados pelo `pandas_ta` e do formato
retornado pelo `yfinance`. Essas interfaces mudam entre versões. A revisão
implementa Bollinger/SMA diretamente e normaliza colunas simples ou
MultiIndex do yfinance.

### 6. Custos incompletos

Havia comissão de 0,20%, mas não slippage. A revisão adiciona 5 pontos-base
de slippage e aplica custos também à compra inicial do benchmark.

### 7. Saída difícil de auditar

O resultado principal era impresso no terminal e um gráfico era aberto no
navegador. A revisão salva parâmetros, grid completo, trades, curva de
patrimônio, walk-forward e gráficos em arquivos versionáveis.

## Como explicar o projeto em 60 segundos

> Eu construí uma estratégia para ITUB4 que combina filtro de tendência com
> reversão à média usando Bandas de Bollinger. Na primeira versão, eu otimizei
> os parâmetros e avaliei no mesmo período, o que pode gerar overfitting.
> Depois revisei o experimento: selecionei os parâmetros em 2021 e 2022,
> testei em 2023 e 2024, incluí comissão e slippage, comparei com buy and
> hold e fiz walk-forward. A estratégia reduziu drawdown porque ficou pouco
> exposta, mas retornou -0,60% contra 40,90% do benchmark. Minha conclusão foi
> que a regra, do jeito que estava, não demonstrou vantagem robusta. O valor
> do projeto foi aprender a validar uma hipótese quantitativa sem maquiar o
> resultado.

## Perguntas prováveis e respostas curtas

### Por que separar treino e teste?

Porque escolher parâmetros olhando o período inteiro usa informação do futuro.
O teste precisa simular o que aconteceria se a decisão tivesse sido tomada
antes de observar aqueles dados.

### Por que o Sharpe original podia enganar?

Porque ele foi maximizado entre várias combinações e calculado com pouquíssimas
operações. Quanto mais combinações testamos, maior a chance de uma parecer boa
por sorte.

### A estratégia é ruim porque perdeu para o buy and hold?

Ela não demonstrou vantagem de retorno. Ela teve menor volatilidade e menor
drawdown, mas isso ocorreu porque ficou em caixa em 88,18% dos pregões do
teste. Para afirmar utilidade, seria preciso comparar também com uma alocação
parcial permanente ou com caixa remunerado ao CDI.

### Por que executar na abertura seguinte?

O sinal usa o fechamento do dia. Executar nesse mesmo fechamento pressupõe
conhecer o preço final e ainda conseguir operar nele. A abertura seguinte é
uma premissa mais conservadora e operacionalmente plausível.

### Qual é a maior limitação?

A combinação de um único ativo com poucos trades. Isso limita qualquer
conclusão estatística. A próxima etapa seria aplicar o mesmo protocolo, sem
mudar a regra depois de ver o resultado, a uma cesta ampla e líquida.

### O que você faria diferente em uma versão 2?

Eu pré-definiria hipóteses de gestão de risco, como saída por perda de
tendência ou limite de tempo, testaria em vários ativos e incluiria CDI no
caixa. Também mediria a sensibilidade a custos antes de procurar novos
parâmetros.

## Frase para o currículo

**Projeto quantitativo em Python (ITUB4):** backtest de reversão à média com
Bandas de Bollinger e filtro de tendência; validação treino/teste e
walk-forward, custos de transação, benchmark buy and hold, testes
automatizados e análise de overfitting.

Não escreva que a estratégia foi lucrativa ou que “bateu o mercado”. A força
do projeto é a validação honesta.
