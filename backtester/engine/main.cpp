#include "backtester.hpp"
#include <iomanip>
#include <iostream>
#include <string>

using namespace paradox::backtester;

int main(int argc, char *argv[]) {
    std::string csvPath;
    std::string ticker;
    std::string strategyName = "sma";
    double initialCash = 100000.0;

    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--csv" && i + 1 < argc) csvPath = argv[++i];
        else if (arg == "--ticker" && i + 1 < argc) ticker = argv[++i];
        else if (arg == "--strategy" && i + 1 < argc) strategyName = argv[++i];
        else if (arg == "--cash" && i + 1 < argc) initialCash = std::stod(argv[++i]);
    }

    if (csvPath.empty() || ticker.empty()) {
        std::cerr << "Usage: backtester_cli --csv <path> --ticker <SYMBOL> [--strategy sma|mean_rev|buy_hold] [--cash 100000]\n";
        return 1;
    }

    StrategyType st = StrategyType::SMA_CROSSOVER;
    if (strategyName == "buy_hold") st = StrategyType::BUY_AND_HOLD;
    else if (strategyName == "mean_rev") st = StrategyType::MEAN_REVERSION;
    else if (strategyName != "sma") {
        std::cerr << "Unknown strategy: " << strategyName << "\n";
        return 1;
    }

    try {
        auto bars = loadBarsFromCsv(csvPath, ticker);
        BacktestConfig cfg;
        cfg.initial_cash = initialCash;
        Backtester bt(cfg);
        auto res = bt.run(bars, st);

        std::cout << std::fixed << std::setprecision(4);
        std::cout << "TICKER=" << res.ticker << "\n";
        std::cout << "BARS=" << res.bars_processed << "\n";
        std::cout << "INITIAL_CASH=" << res.initial_cash << "\n";
        std::cout << "FINAL_EQUITY=" << res.final_equity << "\n";
        std::cout << "TOTAL_RETURN_PCT=" << res.total_return_pct << "\n";
        std::cout << "MAX_DRAWDOWN_PCT=" << res.max_drawdown_pct << "\n";
        std::cout << "SHARPE_RATIO=" << res.sharpe_ratio << "\n";
        std::cout << "TOTAL_TRADES=" << res.total_trades << "\n";
        std::cout << "WIN_RATE_PCT=" << res.win_rate_pct << "\n";
    } catch (const std::exception &ex) {
        std::cerr << "Backtest error: " << ex.what() << "\n";
        return 1;
    }
    return 0;
}
