# ITUB4 Quant Backtest — auditoria de uma estratégia híbrida

Projeto de finanças quantitativas que testa uma estratégia de **reversão à
média com filtro de tendência** em ITUB4 e, principalmente, audita se o
resultado sobrevive a uma validação fora da amostra.

A versão original foi desenvolvida para o desafio **Quant.AI do Itaú (2025)**.
Nesta revisão, o objetivo deixou de ser apenas encontrar os parâmetros com o
maior Sharpe no período inteiro e passou a ser responder a uma pergunta mais
honesta:

> A estratégia continua fazendo sentido quando os parâmetros são escolhidos
> sem olhar para o período de teste?

## Resultado principal

Os parâmetros foram selecionados somente com dados de **2021–2022**. O teste
foi feito em **2023–2024**, sem usar esse período na otimização.

| Métrica no teste (2023–2024) | Estratégia | Buy and hold |
|---|---:|---:|
| Retorno total | **-0,60%** | **40,90%** |
| CAGR | -0,30% | 18,77% |
| Volatilidade anual | 6,44% | 21,04% |
| Sharpe (taxa livre de risco = 0) | -0,01 | 0,93 |
| Drawdown máximo | **-6,58%** | -16,48% |
| Exposição ao ativo | 11,82% dos pregões | 100% |
| Operações | 4 | 1 compra inicial |

Parâmetros escolhidos no treino: Bandas de Bollinger de **30 períodos**,
**2 desvios-padrão** e filtro de tendência por SMA de **100 períodos**.

### Interpretação

A estratégia reduziu volatilidade e drawdown porque ficou fora do mercado na
maior parte do tempo. Isso, porém, **não foi suficiente para gerar retorno**:
ela perdeu quase toda a alta de ITUB4 no período e terminou ligeiramente
negativa depois dos custos.

Portanto, a conclusão do projeto não é “descobri uma estratégia lucrativa”.
É mais útil do que isso para pesquisa quantitativa:

- otimizar e avaliar no mesmo período produz uma impressão exagerada de
  qualidade;
- poucos trades tornam o Sharpe muito instável;
- ficar em caixa reduz risco, mas também cria um custo de oportunidade alto
  em um ativo que sobe;
- a regra original não demonstrou vantagem econômica robusta contra o
  benchmark.

![Patrimônio e drawdown no período de teste](results/test_equity_drawdown.png)

## Regra da estratégia

1. Calcula as Bandas de Bollinger e uma média móvel simples longa.
2. Gera sinal de compra no fechamento quando:
   - o preço está acima da SMA longa, indicando tendência de alta; e
   - o preço está abaixo da banda inferior, indicando uma queda curta
     potencialmente exagerada.
3. Executa a compra na **abertura do pregão seguinte**.
4. Gera sinal de venda quando o fechamento volta acima da banda central.
5. Executa a venda na abertura seguinte.

Não há venda a descoberto, alavancagem ou posição parcial: a simulação é
long-only e usa todo o caixa disponível em cada compra, com ações fracionárias
para simplificar a contabilidade.

![Preço, indicadores e operações](results/test_price_signals.png)

## Desenho da validação

| Etapa | Período | Uso |
|---|---|---|
| Aquecimento dos indicadores | 2020 | Calcula SMA/Bollinger sem operar |
| Treino | 2021–2022 | Grid search de 18 combinações |
| Teste | 2023–2024 | Avaliação fora da otimização |
| Walk-forward | Teste em 2023 e depois em 2024 | Reotimiza só com o passado de cada janela |

No grid search, foram testados:

- período de Bollinger: 20, 30 ou 40;
- largura da banda: 2,0 ou 2,5 desvios-padrão;
- SMA de tendência: 100, 150 ou 200 períodos.

A seleção maximizou o Sharpe do treino entre combinações com pelo menos três
operações. Esse mínimo evita premiar uma combinação sustentada por um único
trade. Mesmo assim, todas as combinações elegíveis tiveram desempenho fraco
no treino — um sinal adicional de que a regra não tinha uma vantagem clara.

### Walk-forward

| Ano de teste | Parâmetros escolhidos com dados anteriores | Estratégia | Buy and hold |
|---|---|---:|---:|
| 2023 | Bollinger 30, 2,0 desvios, SMA 100 | 0,86% | 45,16% |
| 2024 | Bollinger 40, 2,0 desvios, SMA 100 | 3,65% | -3,00% |

Os dois anos contam histórias diferentes. Isso reforça que o resultado depende
muito do regime de mercado e que dois anos de teste, com poucas operações,
não bastam para declarar uma vantagem estatística.

## Custos e premissas

- Capital inicial: R$ 100.000.
- Comissão: 0,20% por compra e por venda.
- Slippage: 5 pontos-base contra o preço de execução.
- Sinal no fechamento e execução na abertura seguinte.
- Preços diários ajustados por proventos e desdobramentos via Yahoo Finance.
- Caixa parado rende 0% na simulação.
- Sharpe calculado com taxa livre de risco igual a zero.
- Impostos, taxas de custódia, spread intradiário e impacto de mercado não
  foram modelados separadamente.
- Uma posição aberta no fim do período é marcada a mercado, sem inventar uma
  venda no último dia.

Essas premissas são explícitas para que outra pessoa possa reproduzir,
criticar e alterar o experimento.

## Como executar

Requer Python 3.10 ou superior.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python quant_backtest.py --refresh-data
```

No Windows, a ativação do ambiente virtual é:

```powershell
.venv\Scripts\Activate.ps1
```

Para rodar os testes:

```bash
pip install pytest
python -m pytest -q
```

Também é possível alterar ativo, datas e custos pela linha de comando:

```bash
python quant_backtest.py --help
```

## Estrutura do repositório

```text
.
├── quant_backtest.py          # dados, indicadores, simulação, otimização e gráficos
├── requirements.txt
├── tests/
│   └── test_quant_backtest.py
├── results/
│   ├── summary.json
│   ├── grid_search_train.csv
│   ├── walk_forward.csv
│   ├── test_equity.csv
│   ├── test_trades.csv
│   ├── test_equity_drawdown.png
│   └── test_price_signals.png
└── docs/
    ├── AUDITORIA_E_ROTEIRO_ENTREVISTA.md
    └── ProjetoFinalQuant_original.py
```

## O que mudou em relação à versão original

- Separação entre treino e teste, em vez de otimizar e avaliar em 2021–2024
  ao mesmo tempo.
- Walk-forward anual.
- Benchmark buy and hold com os mesmos custos iniciais.
- Slippage além da comissão.
- Dados de aquecimento para a SMA longa não começar “cega” em 2021.
- Normalização da saída do yfinance, que mudou de formato entre versões.
- Remoção da dependência de `pandas_ta` e `backtesting`, com indicadores e
  simulação implementados de forma transparente.
- Resultados salvos em CSV/JSON e gráficos em PNG, em vez de depender de uma
  janela aberta no navegador.
- Testes automatizados para indicadores, drawdown, custos e formato dos dados.
- Limitações e interpretação documentadas.

## Limitações

1. **Um único ativo.** ITUB4 pode não representar outros bancos ou ações.
2. **Poucas operações.** Quatro trades no teste principal são insuficientes
   para uma conclusão estatística forte.
3. **Caixa sem remuneração.** Em uma aplicação real no Brasil, o caixa poderia
   render próximo ao CDI; isso mudaria retorno e Sharpe.
4. **Custos simplificados.** Não há imposto de renda, spread variável nem
   impacto de ordens grandes.
5. **Preços ajustados retrospectivamente.** A série do Yahoo Finance pode ser
   revisada quando novos proventos ocorrem.
6. **Teste já observado.** Depois desta análise, qualquer nova regra criada
   olhando para 2023–2024 precisaria de outro período ou de outros ativos para
   uma validação realmente nova.
7. **Sem gestão de risco ativa.** A regra original não tem stop-loss, limite
   de tempo em posição nem dimensionamento por volatilidade.

## Próximos experimentos possíveis

- Repetir o protocolo em uma cesta líquida de ações, sem escolher os ativos
  pelo resultado.
- Comparar caixa remunerado ao CDI.
- Testar, como hipóteses separadas e pré-definidas, saída na banda superior,
  stop por perda de tendência e limite máximo de dias em posição.
- Medir sensibilidade a comissão e slippage.
- Usar bootstrap por blocos para estimar incerteza sem tratar trades como
  observações independentes perfeitas.

> Este repositório é um estudo educacional de backtesting. Não é recomendação
> de investimento.
