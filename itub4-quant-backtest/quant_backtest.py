"""Backtest reproduzível de uma estratégia híbrida para ITUB4.

Estratégia
----------
* Tendência: só procura compras quando o fechamento está acima de uma média
  móvel simples longa.
* Reversão à média: compra quando o fechamento cai abaixo da banda inferior
  de Bollinger e vende quando ele volta acima da banda central.
* Execução: o sinal é calculado no fechamento e executado na abertura do
  pregão seguinte, com comissão e slippage configuráveis.

A otimização de parâmetros usa somente o período de treino. O período de
teste permanece fora da seleção dos parâmetros, reduzindo o risco de
apresentar como "resultado" um número obtido por overfitting.
"""

from __future__ import annotations

import argparse
import itertools
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

TRADING_DAYS = 252
REQUIRED_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


@dataclass(frozen=True)
class StrategyParams:
    bb_period: int = 20
    bb_std: float = 2.0
    trend_period: int = 200


@dataclass(frozen=True)
class BacktestConfig:
    initial_cash: float = 100_000.0
    commission: float = 0.002  # 0,20% por operação
    slippage_bps: float = 5.0  # 0,05% contra o preço de execução
    risk_free_annual: float = 0.0


@dataclass
class BacktestResult:
    params: StrategyParams
    equity: pd.Series
    benchmark_equity: pd.Series
    trades: pd.DataFrame
    metrics: dict[str, float | int | None]
    benchmark_metrics: dict[str, float | int | None]
    exposure: float


# ---------------------------------------------------------------------------
# Dados
# ---------------------------------------------------------------------------

def normalize_ohlcv(data: pd.DataFrame) -> pd.DataFrame:
    """Normaliza a saída do yfinance entre versões da biblioteca."""
    if data.empty:
        raise ValueError("A fonte de dados retornou um DataFrame vazio.")

    frame = data.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        # Versões novas podem retornar (campo, ticker). Mantemos o campo.
        frame.columns = frame.columns.get_level_values(0)

    frame.columns = [str(column).strip().title() for column in frame.columns]
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"Colunas ausentes nos dados: {missing}")

    frame = frame[REQUIRED_COLUMNS].copy()
    frame.index = pd.to_datetime(frame.index).tz_localize(None)
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    frame = frame.dropna(subset=["Open", "High", "Low", "Close"])
    frame["Volume"] = frame["Volume"].fillna(0)
    return frame.astype(float)


def download_data(
    ticker: str,
    start: str,
    end: str,
    cache_path: Path | None = None,
    refresh: bool = False,
) -> pd.DataFrame:
    """Baixa dados diários ajustados, com cache local opcional.

    `end` é exclusivo, seguindo a convenção do yfinance. Portanto, para
    incluir o último pregão de 2024, use end="2025-01-01".
    """
    if cache_path is not None and cache_path.exists() and not refresh:
        cached = pd.read_csv(cache_path, parse_dates=["Date"], index_col="Date")
        return normalize_ohlcv(cached)

    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover - mensagem de instalação
        raise RuntimeError(
            "yfinance não está instalado. Rode: pip install -r requirements.txt"
        ) from exc

    raw = yf.download(
        ticker,
        start=start,
        end=end,
        auto_adjust=True,
        actions=False,
        progress=False,
        threads=False,
    )
    frame = normalize_ohlcv(raw)

    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        frame.rename_axis("Date").to_csv(cache_path)
    return frame


# ---------------------------------------------------------------------------
# Indicadores e métricas
# ---------------------------------------------------------------------------

def add_indicators(data: pd.DataFrame, params: StrategyParams) -> pd.DataFrame:
    """Adiciona Bollinger e SMA usando apenas observações passadas/atuais."""
    frame = data.copy()
    close = frame["Close"]
    frame["bb_mid"] = close.rolling(params.bb_period).mean()
    # Bollinger Bands tradicionalmente usa desvio-padrão populacional.
    rolling_std = close.rolling(params.bb_period).std(ddof=0)
    frame["bb_upper"] = frame["bb_mid"] + params.bb_std * rolling_std
    frame["bb_lower"] = frame["bb_mid"] - params.bb_std * rolling_std
    frame["trend_sma"] = close.rolling(params.trend_period).mean()
    return frame


def max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return float("nan")
    running_peak = equity.cummax()
    return float((equity / running_peak - 1.0).min())


def performance_metrics(
    equity: pd.Series,
    initial_cash: float,
    risk_free_annual: float = 0.0,
) -> dict[str, float | None]:
    """Calcula métricas a partir da curva diária de patrimônio."""
    equity = equity.dropna().astype(float)
    if len(equity) < 2:
        return {
            "total_return": None,
            "cagr": None,
            "annual_volatility": None,
            "sharpe": None,
            "max_drawdown": None,
            "calmar": None,
            "final_equity": float(equity.iloc[-1]) if len(equity) else None,
        }

    daily_returns = equity.pct_change().dropna()
    calendar_days = max((equity.index[-1] - equity.index[0]).days, 1)
    years = calendar_days / 365.25
    total_return = float(equity.iloc[-1] / initial_cash - 1.0)
    cagr = float((equity.iloc[-1] / initial_cash) ** (1.0 / years) - 1.0)
    volatility = float(daily_returns.std(ddof=1) * np.sqrt(TRADING_DAYS))
    excess = daily_returns - risk_free_annual / TRADING_DAYS
    sharpe = (
        float(excess.mean() / excess.std(ddof=1) * np.sqrt(TRADING_DAYS))
        if excess.std(ddof=1) > 0
        else None
    )
    drawdown = max_drawdown(equity)
    calmar = float(cagr / abs(drawdown)) if drawdown < 0 else None

    return {
        "total_return": total_return,
        "cagr": cagr,
        "annual_volatility": volatility,
        "sharpe": sharpe,
        "max_drawdown": drawdown,
        "calmar": calmar,
        "final_equity": float(equity.iloc[-1]),
    }


# ---------------------------------------------------------------------------
# Simulação
# ---------------------------------------------------------------------------

def _buy_and_hold(
    frame: pd.DataFrame, config: BacktestConfig
) -> pd.Series:
    """Benchmark comprado na primeira abertura, com os mesmos custos."""
    slippage = config.slippage_bps / 10_000.0
    first_open = float(frame["Open"].iloc[0]) * (1.0 + slippage)
    shares = config.initial_cash / (first_open * (1.0 + config.commission))
    return (shares * frame["Close"]).rename("benchmark_equity")


def run_backtest(
    data: pd.DataFrame,
    params: StrategyParams,
    start: str | pd.Timestamp,
    end: str | pd.Timestamp,
    config: BacktestConfig = BacktestConfig(),
) -> BacktestResult:
    """Executa a estratégia entre `start` (inclusivo) e `end` (exclusivo).

    Os dados anteriores a `start` são usados somente para aquecer os
    indicadores. Nenhuma posição é herdada de um período anterior.
    """
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    frame_all = add_indicators(data, params)
    frame = frame_all.loc[(frame_all.index >= start_ts) & (frame_all.index < end_ts)].copy()
    if frame.empty:
        raise ValueError(f"Sem dados no período {start_ts.date()} a {end_ts.date()}.")

    slippage = config.slippage_bps / 10_000.0
    cash = float(config.initial_cash)
    shares = 0.0
    pending: str | None = None
    open_trade: dict[str, object] | None = None
    trades: list[dict[str, object]] = []
    equity_values: list[float] = []
    exposed_days = 0
    traded_notional = 0.0

    for date, row in frame.iterrows():
        # 1) Executa na abertura o sinal gerado no fechamento anterior.
        if pending == "buy" and shares == 0.0:
            execution_price = float(row["Open"]) * (1.0 + slippage)
            shares = cash / (execution_price * (1.0 + config.commission))
            traded_notional += shares * execution_price
            cash = 0.0
            open_trade = {
                "entry_date": date,
                "entry_price": execution_price,
                "shares": shares,
                "entry_equity": shares * execution_price * (1.0 + config.commission),
            }
        elif pending == "sell" and shares > 0.0 and open_trade is not None:
            execution_price = float(row["Open"]) * (1.0 - slippage)
            proceeds = shares * execution_price * (1.0 - config.commission)
            traded_notional += shares * execution_price
            entry_equity = float(open_trade["entry_equity"])
            trades.append(
                {
                    "entry_date": open_trade["entry_date"],
                    "exit_date": date,
                    "entry_price": open_trade["entry_price"],
                    "exit_price": execution_price,
                    "shares": shares,
                    "net_return": proceeds / entry_equity - 1.0,
                    "holding_days": (date - pd.Timestamp(open_trade["entry_date"])).days,
                    "status": "closed",
                }
            )
            cash = proceeds
            shares = 0.0
            open_trade = None
        pending = None

        # 2) Marca o patrimônio a mercado no fechamento.
        equity_values.append(cash + shares * float(row["Close"]))
        if shares > 0:
            exposed_days += 1

        # 3) Gera o próximo sinal somente com informação disponível hoje.
        indicators_ready = pd.notna(row["bb_lower"]) and pd.notna(row["trend_sma"])
        if indicators_ready:
            if shares == 0.0:
                if row["Close"] > row["trend_sma"] and row["Close"] < row["bb_lower"]:
                    pending = "buy"
            elif row["Close"] > row["bb_mid"]:
                pending = "sell"

    # Posição aberta no fim é marcada a mercado, sem inventar uma venda.
    if open_trade is not None and shares > 0:
        last_close = float(frame["Close"].iloc[-1])
        entry_equity = float(open_trade["entry_equity"])
        trades.append(
            {
                "entry_date": open_trade["entry_date"],
                "exit_date": pd.NaT,
                "entry_price": open_trade["entry_price"],
                "exit_price": last_close,
                "shares": shares,
                "net_return": shares * last_close / entry_equity - 1.0,
                "holding_days": (frame.index[-1] - pd.Timestamp(open_trade["entry_date"])).days,
                "status": "open_mark_to_market",
            }
        )

    equity = pd.Series(equity_values, index=frame.index, name="strategy_equity")
    benchmark = _buy_and_hold(frame, config)
    trades_frame = pd.DataFrame(trades)
    closed = (
        trades_frame.loc[trades_frame["status"] == "closed"]
        if not trades_frame.empty
        else trades_frame
    )

    metrics: dict[str, float | int | None] = dict(
        performance_metrics(equity, config.initial_cash, config.risk_free_annual)
    )
    metrics.update(
        {
            "trades_total": int(len(trades_frame)),
            "trades_closed": int(len(closed)),
            "win_rate_closed": (
                float((closed["net_return"] > 0).mean()) if len(closed) else None
            ),
            "average_closed_trade_return": (
                float(closed["net_return"].mean()) if len(closed) else None
            ),
            "exposure": exposed_days / len(frame),
            "turnover_vs_initial_cash": traded_notional / config.initial_cash,
        }
    )
    benchmark_metrics: dict[str, float | int | None] = dict(
        performance_metrics(benchmark, config.initial_cash, config.risk_free_annual)
    )

    return BacktestResult(
        params=params,
        equity=equity,
        benchmark_equity=benchmark,
        trades=trades_frame,
        metrics=metrics,
        benchmark_metrics=benchmark_metrics,
        exposure=exposed_days / len(frame),
    )


# ---------------------------------------------------------------------------
# Otimização sem contaminar o teste
# ---------------------------------------------------------------------------

def parameter_grid() -> Iterable[StrategyParams]:
    for bb_period, bb_std, trend_period in itertools.product(
        (20, 30, 40), (2.0, 2.5), (100, 150, 200)
    ):
        yield StrategyParams(bb_period, bb_std, trend_period)


def optimize_on_train(
    data: pd.DataFrame,
    train_start: str,
    train_end: str,
    config: BacktestConfig,
    min_trades: int = 3,
) -> tuple[StrategyParams, pd.DataFrame]:
    """Escolhe parâmetros no treino, exigindo um mínimo de operações.

    O mínimo de trades evita selecionar uma combinação que "vence" com uma
    única operação sortuda. Todas as combinações são devolvidas para que a
    sensibilidade dos parâmetros possa ser inspecionada.
    """
    rows: list[dict[str, object]] = []
    for params in parameter_grid():
        result = run_backtest(data, params, train_start, train_end, config)
        rows.append({**asdict(params), **result.metrics})

    grid = pd.DataFrame(rows)
    eligible = grid.loc[grid["trades_total"] >= min_trades]
    pool = eligible if not eligible.empty else grid
    best_row = pool.sort_values(
        ["sharpe", "total_return"], ascending=False, na_position="last"
    ).iloc[0]
    best = StrategyParams(
        bb_period=int(best_row["bb_period"]),
        bb_std=float(best_row["bb_std"]),
        trend_period=int(best_row["trend_period"]),
    )
    return best, grid.sort_values("sharpe", ascending=False, na_position="last")


def walk_forward(
    data: pd.DataFrame,
    folds: list[tuple[str, str, str]],
    config: BacktestConfig,
) -> pd.DataFrame:
    """Avalia janelas expansíveis: treina no passado, testa no ano seguinte."""
    rows: list[dict[str, object]] = []
    for train_start, test_start, test_end in folds:
        params, _ = optimize_on_train(data, train_start, test_start, config)
        result = run_backtest(data, params, test_start, test_end, config)
        rows.append(
            {
                "train_start": train_start,
                "test_start": test_start,
                "test_end_exclusive": test_end,
                **asdict(params),
                **{f"strategy_{k}": v for k, v in result.metrics.items()},
                **{f"benchmark_{k}": v for k, v in result.benchmark_metrics.items()},
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Saídas
# ---------------------------------------------------------------------------

def _format_percent(value: float | int | None) -> str:
    return "n/d" if value is None or pd.isna(value) else f"{float(value):.2%}"


def _format_number(value: float | int | None) -> str:
    return "n/d" if value is None or pd.isna(value) else f"{float(value):.2f}"


def save_charts(
    data: pd.DataFrame,
    result: BacktestResult,
    test_start: str,
    test_end: str,
    output_dir: Path,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    axes[0].plot(result.equity.index, result.equity.values, label="Estratégia")
    axes[0].plot(
        result.benchmark_equity.index,
        result.benchmark_equity.values,
        label="Buy and hold",
        alpha=0.85,
    )
    axes[0].set_title("Patrimônio no período de teste (fora da otimização)")
    axes[0].set_ylabel("R$")
    axes[0].grid(alpha=0.25)
    axes[0].legend()

    for series, label in (
        (result.equity, "Estratégia"),
        (result.benchmark_equity, "Buy and hold"),
    ):
        drawdown = series / series.cummax() - 1.0
        axes[1].plot(drawdown.index, drawdown.values * 100, label=label)
    axes[1].set_title("Drawdown")
    axes[1].set_ylabel("%")
    axes[1].grid(alpha=0.25)
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(output_dir / "test_equity_drawdown.png", dpi=160)
    plt.close(fig)

    frame = add_indicators(data, result.params)
    frame = frame.loc[(frame.index >= test_start) & (frame.index < test_end)]
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.plot(frame.index, frame["Close"], label="Fechamento", linewidth=1.2)
    ax.plot(frame.index, frame["bb_mid"], label="Banda central", alpha=0.8)
    ax.plot(frame.index, frame["bb_upper"], label="Banda superior", alpha=0.65)
    ax.plot(frame.index, frame["bb_lower"], label="Banda inferior", alpha=0.65)
    ax.plot(frame.index, frame["trend_sma"], label="SMA de tendência", alpha=0.8)
    if not result.trades.empty:
        ax.scatter(
            pd.to_datetime(result.trades["entry_date"]),
            result.trades["entry_price"],
            marker="^",
            s=70,
            label="Compra executada",
            zorder=5,
        )
        closed = result.trades.loc[result.trades["status"] == "closed"]
        if not closed.empty:
            ax.scatter(
                pd.to_datetime(closed["exit_date"]),
                closed["exit_price"],
                marker="v",
                s=70,
                label="Venda executada",
                zorder=5,
            )
    ax.set_title("ITUB4, indicadores e operações no período de teste")
    ax.set_ylabel("Preço ajustado (R$)")
    ax.grid(alpha=0.25)
    ax.legend(ncol=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_dir / "test_price_signals.png", dpi=160)
    plt.close(fig)


def build_summary(
    ticker: str,
    train_start: str,
    test_start: str,
    test_end: str,
    config: BacktestConfig,
    best_params: StrategyParams,
    test_result: BacktestResult,
) -> dict[str, object]:
    return {
        "ticker": ticker,
        "train_period": {"start_inclusive": train_start, "end_exclusive": test_start},
        "test_period": {"start_inclusive": test_start, "end_exclusive": test_end},
        "selected_params_from_train_only": asdict(best_params),
        "config": asdict(config),
        "test_strategy_metrics": test_result.metrics,
        "test_buy_and_hold_metrics": test_result.benchmark_metrics,
        "methodology_notes": [
            "Parâmetros selecionados somente no treino.",
            "Sinal no fechamento; execução na abertura seguinte.",
            "Comissão e slippage incluídos na estratégia e no benchmark.",
            "Preços ajustados por proventos/desdobramentos via yfinance.",
            "Posição aberta ao final é marcada a mercado, sem venda fictícia.",
        ],
    }


def print_report(summary: dict[str, object]) -> None:
    strategy = summary["test_strategy_metrics"]  # type: ignore[assignment]
    benchmark = summary["test_buy_and_hold_metrics"]  # type: ignore[assignment]
    print("\nParâmetros escolhidos apenas no treino:")
    print(summary["selected_params_from_train_only"])
    print("\nPeríodo de teste")
    print(
        "Estratégia: retorno "
        f"{_format_percent(strategy['total_return'])}, Sharpe "
        f"{_format_number(strategy['sharpe'])}, drawdown máximo "
        f"{_format_percent(strategy['max_drawdown'])}, trades "
        f"{strategy['trades_total']}."
    )
    print(
        "Buy and hold: retorno "
        f"{_format_percent(benchmark['total_return'])}, Sharpe "
        f"{_format_number(benchmark['sharpe'])}, drawdown máximo "
        f"{_format_percent(benchmark['max_drawdown'])}."
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", default="ITUB4.SA")
    parser.add_argument("--warmup-start", default="2020-01-01")
    parser.add_argument("--train-start", default="2021-01-01")
    parser.add_argument("--test-start", default="2023-01-01")
    parser.add_argument("--test-end", default="2025-01-01", help="Data final exclusiva")
    parser.add_argument("--initial-cash", type=float, default=100_000.0)
    parser.add_argument("--commission", type=float, default=0.002)
    parser.add_argument("--slippage-bps", type=float, default=5.0)
    parser.add_argument("--risk-free-annual", type=float, default=0.0)
    parser.add_argument("--output-dir", type=Path, default=Path("results"))
    parser.add_argument("--cache", type=Path, default=Path("data/prices.csv"))
    parser.add_argument("--refresh-data", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = BacktestConfig(
        initial_cash=args.initial_cash,
        commission=args.commission,
        slippage_bps=args.slippage_bps,
        risk_free_annual=args.risk_free_annual,
    )
    data = download_data(
        args.ticker,
        start=args.warmup_start,
        end=args.test_end,
        cache_path=args.cache,
        refresh=args.refresh_data,
    )

    best_params, grid = optimize_on_train(
        data, args.train_start, args.test_start, config
    )
    test_result = run_backtest(
        data, best_params, args.test_start, args.test_end, config
    )
    folds = walk_forward(
        data,
        folds=[
            (args.train_start, "2023-01-01", "2024-01-01"),
            (args.train_start, "2024-01-01", "2025-01-01"),
        ],
        config=config,
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    grid.to_csv(args.output_dir / "grid_search_train.csv", index=False)
    folds.to_csv(args.output_dir / "walk_forward.csv", index=False)
    pd.DataFrame(
        {
            "strategy_equity": test_result.equity,
            "benchmark_equity": test_result.benchmark_equity,
        }
    ).rename_axis("Date").to_csv(args.output_dir / "test_equity.csv")
    test_result.trades.to_csv(args.output_dir / "test_trades.csv", index=False)
    save_charts(data, test_result, args.test_start, args.test_end, args.output_dir)

    summary = build_summary(
        args.ticker,
        args.train_start,
        args.test_start,
        args.test_end,
        config,
        best_params,
        test_result,
    )
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print_report(summary)
    print(f"\nArquivos gerados em: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
