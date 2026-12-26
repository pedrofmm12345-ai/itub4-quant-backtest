pedrofmm12345-ai
itub4-quant-backtest
Repository navigation
Code
Issues
Pull requests
Agents
Actions
Projects
Security and quality
Insights
Settings
Files
Go to file
t
T
itub4-quant-backtest
.github/workflows
data
docs
results
tests
.gitignore
README.md
quant_backtest.py
requirements.txt
itub4-quant-backtest/itub4-quant-backtest
/
README.md
in
main

Edit

Preview
Indent mode

Spaces
Indent size

2
Line wrap mode

Soft wrap
Editing README.md file contents
1
2
3
4
5
6
7
8
9
10
11
12
13
14
15
16
17
18
19
20
21
22
23
24
25
26
27
28
29
30
31
32
33
34
35
36
37
38
39
40
41
42
43
44
45
46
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
Use Control + Shift + m to toggle the tab key moving focus. Alternatively, use esc then tab to move to the next interactive element on the page.
Nenhum arquivo escolhido
Attach files by dragging & dropping, selecting or pasting them.
