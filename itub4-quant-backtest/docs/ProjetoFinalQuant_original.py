# ==============================================================================
# PROJETO FINAL: OTIMIZADOR QUANT HÍBRIDO (VERSÃO VS CODE)
# ==============================================================================

import pandas as pd
import yfinance as yf
import pandas_ta as ta
from backtesting import Backtest, Strategy
import time
import warnings

warnings.filterwarnings("ignore")

print("\n--- Ambiente Configurado. Iniciando o script. ---")

# ==============================================================================
# PAINEL DE CONTROLE
# ==============================================================================
TICKER = "ITUB4.SA"
DATA_INICIO = "2021-01-01"
DATA_FIM = "2024-12-31"

GRID_DE_PARAMETROS = {
    'bb_periodo': range(20, 41, 10),
    'bb_desvio': [2.0, 2.5],
    'filtro_tendencia': range(100, 201, 50)
}

# ==============================================================================
# MOTOR DE ANÁLISE
# ==============================================================================

class EstrategiaHibrida(Strategy):
    bb_periodo = 20
    bb_desvio = 2.0
    filtro_tendencia = 200

    def init(self):
        df = self.data.df.copy()
        df.ta.bbands(length=self.bb_periodo, std=self.bb_desvio, append=True)
        df.ta.sma(length=self.filtro_tendencia, append=True)
        
        self.lower_band = self.I(lambda: df[f'BBL_{self.bb_periodo}_{self.bb_desvio}'])
        self.mid_band = self.I(lambda: df[f'BBM_{self.bb_periodo}_{self.bb_desvio}'])
        self.sma_long = self.I(lambda: df[f'SMA_{self.filtro_tendencia}'])
    
    def next(self):
        if not self.position:
            if self.data.Close[-1] > self.sma_long[-1] and self.data.Close[-1] < self.lower_band[-1]:
                self.buy()
        else:
            if self.data.Close[-1] > self.mid_band[-1]:
                self.position.close()

# --- BLOCO DE EXECUÇÃO PRINCIPAL ---
if __name__ == "__main__":
    print(f"\n--- Baixando dados para {TICKER}... ---")
    dados = yf.download(TICKER, start=DATA_INICIO, end=DATA_FIM, progress=False)
    if dados.empty:
        print(f"❌ Erro: Nenhum dado encontrado.")
        exit()
    print("✅ Dados carregados.")

    print("\n--- Iniciando otimização com Grid Search... ---")
    start_time = time.time()

    otimizador = Backtest(dados, EstrategiaHibrida, cash=100000, commission=.002)
    
    stats, heatmap = otimizador.optimize(
        bb_periodo=GRID_DE_PARAMETROS['bb_periodo'],
        bb_desvio=GRID_DE_PARAMETROS['bb_desvio'],
        filtro_tendencia=GRID_DE_PARAMETROS['filtro_tendencia'],
        maximize='Sharpe Ratio',
        return_heatmap=True
    )
    
    end_time = time.time()
    print(f"\nOtimização concluída em {end_time - start_time:.2f} segundos.")

    print("\n\n==========================================================")
    print("           RESULTADO FINAL DA OTIMIZAÇÃO")
    print("==========================================================")
    print("\nMELHORES PARÂMETROS ENCONTRADOS:")
    print(stats._strategy)
    
    print("\nESTATÍSTICAS DA MELHOR ESTRATÉGIA:")
    print(stats)
    
    print("\nGRÁFICO DA MELHOR ESTRATÉGIA (abrirá no navegador):")
    otimizador.plot(open_browser=True)