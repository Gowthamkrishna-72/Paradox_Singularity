#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace paradox::backtester {

struct Bar {
    std::string date;
    std::string ticker;
    double open = 0.0;
    double high = 0.0;
    double low = 0.0;
    double close = 0.0;
    int64_t volume = 0;
};

struct TradeRecord {
    std::string date;
    std::string side;
    int64_t shares = 0;
    double price = 0.0;
    double fee = 0.0;
    double cash_after = 0.0;
};

struct EquityPoint {
    std::string date;
    double cash = 0.0;
    int64_t shares = 0;
    double close = 0.0;
    double equity = 0.0;
};

struct BacktestConfig {
    double initial_cash = 100000.0;
    double fee_rate = 0.001;      // 0.1%
    double slippage_bps = 0.0;    // basis points
    int short_window = 5;
    int long_window = 20;
};

struct BacktestMetrics {
    std::string ticker;
    std::size_t bars_processed = 0;
    double initial_cash = 0.0;
    double final_equity = 0.0;
    double realized_pnl = 0.0;
    double unrealized_pnl = 0.0;
    double total_return_pct = 0.0;
    double max_drawdown_pct = 0.0;
    double sharpe_ratio = 0.0;
    std::size_t total_trades = 0;
    std::size_t winning_round_trips = 0;
    std::size_t total_round_trips = 0;
    double win_rate_pct = 0.0;
    std::vector<TradeRecord> trades;
    std::vector<EquityPoint> equity_curve;
};

enum class StrategyType { BUY_AND_HOLD, SMA_CROSSOVER, MEAN_REVERSION };

inline std::vector<Bar> loadBarsFromCsv(const std::string &path, const std::string &targetTicker = "") {
    std::ifstream file(path);
    if (!file.is_open()) {
        throw std::runtime_error("Cannot open CSV file: " + path);
    }

    std::string header;
    if (!std::getline(file, header)) {
        throw std::runtime_error("Empty CSV file: " + path);
    }

    // Parse header columns
    std::vector<std::string> cols;
    std::stringstream hss(header);
    std::string col;
    while (std::getline(hss, col, ',')) {
        if (!col.empty() && col.back() == '\r') col.pop_back();
        cols.push_back(col);
    }

    auto findCol = [&](const std::string &name) -> int {
        for (std::size_t i = 0; i < cols.size(); ++i) {
            if (cols[i] == name) return static_cast<int>(i);
        }
        return -1;
    };

    int idxDate = findCol("date");
    int idxTicker = findCol("ticker");
    int idxOpen = findCol("open");
    int idxHigh = findCol("high");
    int idxLow = findCol("low");
    int idxClose = findCol("close");
    int idxVolume = findCol("volume");

    if (idxDate < 0 || idxTicker < 0 || idxOpen < 0 || idxHigh < 0 ||
        idxLow < 0 || idxClose < 0 || idxVolume < 0) {
        throw std::runtime_error("CSV missing required columns (date,ticker,open,high,low,close,volume)");
    }

    std::vector<Bar> bars;
    std::string line;
    while (std::getline(file, line)) {
        if (line.empty()) continue;
        if (line.back() == '\r') line.pop_back();

        std::vector<std::string> fields;
        std::stringstream ss(line);
        std::string item;
        while (std::getline(ss, item, ',')) {
            fields.push_back(item);
        }
        if (fields.size() != cols.size()) {
            throw std::runtime_error("Malformed CSV row: " + line);
        }

        const std::string &ticker = fields[idxTicker];
        if (!targetTicker.empty() && ticker != targetTicker) {
            continue;
        }

        Bar b;
        b.date = fields[idxDate];
        b.ticker = ticker;
        b.open = std::stod(fields[idxOpen]);
        b.high = std::stod(fields[idxHigh]);
        b.low = std::stod(fields[idxLow]);
        b.close = std::stod(fields[idxClose]);
        b.volume = std::stoll(fields[idxVolume]);

        if (!std::isfinite(b.open) || !std::isfinite(b.high) ||
            !std::isfinite(b.low) || !std::isfinite(b.close) ||
            b.open <= 0 || b.high <= 0 || b.low <= 0 || b.close <= 0 || b.volume < 0) {
            throw std::runtime_error("Invalid OHLCV values in row: " + line);
        }

        bars.push_back(std::move(b));
    }

    std::sort(bars.begin(), bars.end(), [](const Bar &a, const Bar &b) {
        return a.date < b.date;
    });

    return bars;
}

class Backtester {
public:
    explicit Backtester(BacktestConfig cfg = {}) : cfg_(cfg) {
        if (cfg_.initial_cash <= 0.0) throw std::invalid_argument("initial_cash must be positive");
        if (cfg_.fee_rate < 0.0 || cfg_.slippage_bps < 0.0) throw std::invalid_argument("fees/slippage cannot be negative");
    }

    BacktestMetrics run(const std::vector<Bar> &bars, StrategyType strategy) const {
        if (bars.empty()) {
            throw std::invalid_argument("Cannot run backtest on empty bar series");
        }

        BacktestMetrics metrics;
        metrics.ticker = bars.front().ticker;
        metrics.bars_processed = bars.size();
        metrics.initial_cash = cfg_.initial_cash;

        double cash = cfg_.initial_cash;
        int64_t shares = 0;
        double entryPrice = 0.0;
        double entryFee = 0.0;
        double peakEquity = cfg_.initial_cash;
        double maxDrawdown = 0.0;

        std::vector<double> dailyReturns;
        double prevEquity = cfg_.initial_cash;

        auto execBuy = [&](const std::string &date, double refPrice) {
            double fillPrice = refPrice * (1.0 + cfg_.slippage_bps / 10000.0);
            int64_t qty = static_cast<int64_t>(std::floor(cash / (fillPrice * (1.0 + cfg_.fee_rate))));
            if (qty <= 0) return;
            double notional = qty * fillPrice;
            double fee = notional * cfg_.fee_rate;
            if (cash < notional + fee) return;
            cash -= (notional + fee);
            shares += qty;
            entryPrice = fillPrice;
            entryFee = fee;
            metrics.trades.push_back({date, "BUY", qty, fillPrice, fee, cash});
        };

        auto execSell = [&](const std::string &date, double refPrice) {
            if (shares <= 0) return;
            double fillPrice = refPrice * (1.0 - cfg_.slippage_bps / 10000.0);
            double notional = shares * fillPrice;
            double fee = notional * cfg_.fee_rate;
            cash += (notional - fee);
            double tradePnl = (fillPrice - entryPrice) * shares - entryFee - fee;
            metrics.realized_pnl += tradePnl;
            metrics.total_round_trips++;
            if (tradePnl > 0.0) {
                metrics.winning_round_trips++;
            }
            metrics.trades.push_back({date, "SELL", shares, fillPrice, fee, cash});
            shares = 0;
            entryPrice = 0.0;
            entryFee = 0.0;
        };

        for (std::size_t i = 0; i < bars.size(); ++i) {
            if (strategy == StrategyType::BUY_AND_HOLD) {
                if (i == 0 && shares == 0) {
                    execBuy(bars[i].date, bars[i].close);
                }
            } else if (strategy == StrategyType::SMA_CROSSOVER && i >= static_cast<std::size_t>(cfg_.long_window)) {
                double shortSum = 0.0, longSum = 0.0;
                for (int k = 0; k < cfg_.short_window; ++k) shortSum += bars[i - 1 - k].close;
                for (int k = 0; k < cfg_.long_window; ++k) longSum += bars[i - 1 - k].close;
                double shortSma = shortSum / cfg_.short_window;
                double longSma = longSum / cfg_.long_window;

                if (shortSma > longSma && shares == 0) {
                    execBuy(bars[i].date, bars[i].open);
                } else if (shortSma < longSma && shares > 0) {
                    execSell(bars[i].date, bars[i].open);
                }
            } else if (strategy == StrategyType::MEAN_REVERSION && i >= static_cast<std::size_t>(cfg_.long_window)) {
                double sum = 0.0;
                for (int k = 0; k < cfg_.long_window; ++k) sum += bars[i - 1 - k].close;
                double mean = sum / cfg_.long_window;
                double sq = 0.0;
                for (int k = 0; k < cfg_.long_window; ++k) {
                    double diff = bars[i - 1 - k].close - mean;
                    sq += diff * diff;
                }
                double stdev = std::sqrt(sq / cfg_.long_window);
                double prevClose = bars[i - 1].close;
                if (stdev > 1e-9) {
                    double z = (prevClose - mean) / stdev;
                    if (z <= -1.5 && shares == 0) {
                        execBuy(bars[i].date, bars[i].open);
                    } else if (z >= 0.0 && shares > 0) {
                        execSell(bars[i].date, bars[i].open);
                    }
                }
            }

            double equity = cash + shares * bars[i].close;
            if (equity > peakEquity) peakEquity = equity;
            double dd = (peakEquity > 0.0) ? ((peakEquity - equity) / peakEquity) * 100.0 : 0.0;
            if (dd > maxDrawdown) maxDrawdown = dd;

            if (i > 0 && prevEquity > 0.0) {
                dailyReturns.push_back((equity - prevEquity) / prevEquity);
            }
            prevEquity = equity;
            metrics.equity_curve.push_back({bars[i].date, cash, shares, bars[i].close, equity});
        }

        metrics.final_equity = prevEquity;
        metrics.unrealized_pnl = (shares > 0)
            ? ((bars.back().close - entryPrice) * shares - entryFee)
            : 0.0;
        metrics.total_return_pct = ((metrics.final_equity - cfg_.initial_cash) / cfg_.initial_cash) * 100.0;
        metrics.max_drawdown_pct = maxDrawdown;
        metrics.total_trades = metrics.trades.size();
        metrics.win_rate_pct = (metrics.total_round_trips > 0)
            ? (static_cast<double>(metrics.winning_round_trips) / metrics.total_round_trips) * 100.0
            : 0.0;

        if (dailyReturns.size() >= 2) {
            double meanRet = 0.0;
            for (double r : dailyReturns) meanRet += r;
            meanRet /= dailyReturns.size();
            double var = 0.0;
            for (double r : dailyReturns) var += (r - meanRet) * (r - meanRet);
            double stdRet = std::sqrt(var / (dailyReturns.size() - 1));
            metrics.sharpe_ratio = (stdRet > 1e-12) ? (meanRet / stdRet) * std::sqrt(252.0) : 0.0;
        }

        return metrics;
    }

private:
    BacktestConfig cfg_;
};

}  // namespace paradox::backtester
