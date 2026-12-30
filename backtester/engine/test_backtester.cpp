#include "backtester.hpp"
#include <cassert>
#include <cmath>
#include <iostream>
#include <vector>

using namespace paradox::backtester;

static void testBuyAndHoldWithFees() {
    std::vector<Bar> bars = {
        {"2024-07-01", "TEST", 100.0, 105.0, 99.0, 100.0, 1000},
        {"2024-07-02", "TEST", 102.0, 112.0, 101.0, 110.0, 1200},
        {"2024-07-03", "TEST", 110.0, 125.0, 108.0, 120.0, 1500},
    };
    BacktestConfig cfg;
    cfg.initial_cash = 1000.0;
    cfg.fee_rate = 0.001;
    Backtester bt(cfg);
    auto m = bt.run(bars, StrategyType::BUY_AND_HOLD);
    assert(m.bars_processed == 3);
    assert(m.total_trades == 1);
    assert(m.trades[0].shares == 9);
    // 9 * 120 + (1000 - 900 - 0.9) = 1080 + 99.1 = 1179.1
    assert(std::abs(m.final_equity - 1179.1) < 1e-6);
    // Day 1 equity is 999.10 due to 0.90 fee, so drawdown from 1000.00 is 0.09%
    assert(std::abs(m.max_drawdown_pct - 0.09) < 1e-6);
}

static void testSmaCrossoverAndDrawdown() {
    std::vector<Bar> bars;
    // Generate 30 synthetic bars: downtrend then uptrend
    for (int i = 0; i < 30; ++i) {
        double px = (i < 15) ? (100.0 - i * 2.0) : (70.0 + (i - 15) * 4.0);
        bars.push_back({"2024-01-" + std::to_string(10 + i), "SYN", px, px + 1.0, px - 1.0, px, 1000});
    }
    BacktestConfig cfg;
    cfg.initial_cash = 10000.0;
    cfg.short_window = 3;
    cfg.long_window = 6;
    Backtester bt(cfg);
    auto m = bt.run(bars, StrategyType::SMA_CROSSOVER);
    assert(m.bars_processed == 30);
    assert(m.total_trades >= 1);
    assert(m.final_equity > 10000.0);
}

static void testCsvIntegration() {
    auto bars = loadBarsFromCsv("data/processed/prices_20240701_20240708.csv", "RELIANCE");
    assert(bars.size() == 6);
    Backtester bt;
    auto m = bt.run(bars, StrategyType::BUY_AND_HOLD);
    assert(m.ticker == "RELIANCE");
    assert(m.equity_curve.size() == 6);
    assert(m.realized_pnl == 0.0);
    assert(std::abs((m.realized_pnl + m.unrealized_pnl) - (m.final_equity - m.initial_cash)) < 1e-6);
}

static void testNoLookAheadBias() {
    std::vector<Bar> barsA;
    for (int i = 0; i < 25; ++i) {
        double px = 100.0 + (i % 5);
        barsA.push_back({"2024-02-" + std::to_string(1 + i), "LKA", px, px + 1, px - 1, px, 1000});
    }
    auto barsB = barsA;
    // Perturb the last 5 future bars drastically
    for (int i = 20; i < 25; ++i) {
        barsB[i].open *= 3.0;
        barsB[i].close *= 3.0;
    }
    BacktestConfig cfg;
    cfg.short_window = 3;
    cfg.long_window = 6;
    Backtester bt(cfg);
    auto resA = bt.run(barsA, StrategyType::SMA_CROSSOVER);
    auto resB = bt.run(barsB, StrategyType::SMA_CROSSOVER);
    for (std::size_t i = 0; i < 20; ++i) {
        assert(std::abs(resA.equity_curve[i].equity - resB.equity_curve[i].equity) < 1e-9);
    }
}

int main() {
    testBuyAndHoldWithFees();
    testSmaCrossoverAndDrawdown();
    testCsvIntegration();
    testNoLookAheadBias();
    std::cout << "BACKTESTER ENGINE TESTS: ALL PASSED (4 suites)\n";
    return 0;
}
