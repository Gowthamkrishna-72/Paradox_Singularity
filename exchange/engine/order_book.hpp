#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <deque>
#include <functional>
#include <map>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace paradox::exchange {

enum class Side { BUY, SELL };
enum class OrderType { LIMIT, MARKET };
enum class OrderStatus { NEW, PARTIALLY_FILLED, FILLED, CANCELLED, REJECTED };

struct Order {
    int64_t id = 0;
    Side side = Side::BUY;
    OrderType type = OrderType::LIMIT;
    double price = 0.0;
    int64_t quantity = 0;
    int64_t remaining = 0;
};

struct Trade {
    int64_t trade_id = 0;
    int64_t buy_order_id = 0;
    int64_t sell_order_id = 0;
    double price = 0.0;
    int64_t quantity = 0;
};

struct OrderResult {
    int64_t order_id = 0;
    OrderStatus status = OrderStatus::NEW;
    int64_t filled_quantity = 0;
    int64_t remaining_quantity = 0;
    std::vector<Trade> trades;
    std::string message;
};

struct PriceLevel {
    double price = 0.0;
    int64_t total_quantity = 0;
    std::size_t order_count = 0;
};

class OrderBook {
public:
    OrderResult submitOrder(int64_t id, Side side, OrderType type, double price, int64_t quantity) {
        OrderResult result;
        result.order_id = id;

        if (id <= 0) {
            result.status = OrderStatus::REJECTED;
            result.message = "Order ID must be positive";
            return result;
        }
        if (quantity <= 0) {
            result.status = OrderStatus::REJECTED;
            result.message = "Quantity must be positive";
            return result;
        }
        if (type == OrderType::LIMIT && (!std::isfinite(price) || price <= 0.0)) {
            result.status = OrderStatus::REJECTED;
            result.message = "Limit order price must be finite and positive";
            return result;
        }
        if (activeOrders_.find(id) != activeOrders_.end() || seenOrderIds_.find(id) != seenOrderIds_.end()) {
            result.status = OrderStatus::REJECTED;
            result.message = "Duplicate order ID";
            return result;
        }

        seenOrderIds_[id] = true;

        Order incoming;
        incoming.id = id;
        incoming.side = side;
        incoming.type = type;
        incoming.price = (type == OrderType::MARKET) ? 0.0 : price;
        incoming.quantity = quantity;
        incoming.remaining = quantity;

        if (side == Side::BUY) {
            matchBuy(incoming, result.trades);
        } else {
            matchSell(incoming, result.trades);
        }

        result.filled_quantity = incoming.quantity - incoming.remaining;
        result.remaining_quantity = incoming.remaining;

        if (incoming.remaining == 0) {
            result.status = OrderStatus::FILLED;
        } else if (type == OrderType::MARKET) {
            // Unfilled market order remainder is cancelled immediately (IOC semantics).
            result.status = (result.filled_quantity > 0) ? OrderStatus::PARTIALLY_FILLED : OrderStatus::CANCELLED;
            result.message = "Unfilled market remainder cancelled";
        } else {
            if (side == Side::BUY) {
                auto &queue = buyBook_[incoming.price];
                queue.push_back(incoming);
                activeOrders_[incoming.id] = {Side::BUY, incoming.price};
            } else {
                auto &queue = sellBook_[incoming.price];
                queue.push_back(incoming);
                activeOrders_[incoming.id] = {Side::SELL, incoming.price};
            }
            result.status = (result.filled_quantity > 0) ? OrderStatus::PARTIALLY_FILLED : OrderStatus::NEW;
        }

        return result;
    }

    bool cancelOrder(int64_t id) {
        auto locIt = activeOrders_.find(id);
        if (locIt == activeOrders_.end()) {
            return false;
        }

        Side side = locIt->second.side;
        double price = locIt->second.price;
        activeOrders_.erase(locIt);

        if (side == Side::BUY) {
            auto levelIt = buyBook_.find(price);
            if (levelIt == buyBook_.end()) return false;
            auto &q = levelIt->second;
            for (auto it = q.begin(); it != q.end(); ++it) {
                if (it->id == id) {
                    q.erase(it);
                    break;
                }
            }
            if (q.empty()) buyBook_.erase(levelIt);
        } else {
            auto levelIt = sellBook_.find(price);
            if (levelIt == sellBook_.end()) return false;
            auto &q = levelIt->second;
            for (auto it = q.begin(); it != q.end(); ++it) {
                if (it->id == id) {
                    q.erase(it);
                    break;
                }
            }
            if (q.empty()) sellBook_.erase(levelIt);
        }
        return true;
    }

    OrderResult modifyOrder(int64_t id, double newPrice, int64_t newQuantity) {
        OrderResult result;
        result.order_id = id;

        if (!std::isfinite(newPrice) || newPrice <= 0.0 || newQuantity <= 0) {
            result.status = OrderStatus::REJECTED;
            result.message = "Invalid modify price or quantity";
            return result;
        }

        auto locIt = activeOrders_.find(id);
        if (locIt == activeOrders_.end()) {
            result.status = OrderStatus::REJECTED;
            result.message = "Order not found";
            return result;
        }

        Side side = locIt->second.side;
        double oldPrice = locIt->second.price;

        // If price is unchanged and quantity is reduced, preserve FIFO time priority.
        if (std::abs(oldPrice - newPrice) <= 1e-12) {
            if (side == Side::BUY) {
                auto &q = buyBook_[oldPrice];
                for (auto &ord : q) {
                    if (ord.id == id && newQuantity <= ord.remaining) {
                        ord.remaining = newQuantity;
                        result.status = OrderStatus::NEW;
                        result.remaining_quantity = newQuantity;
                        return result;
                    }
                }
            } else {
                auto &q = sellBook_[oldPrice];
                for (auto &ord : q) {
                    if (ord.id == id && newQuantity <= ord.remaining) {
                        ord.remaining = newQuantity;
                        result.status = OrderStatus::NEW;
                        result.remaining_quantity = newQuantity;
                        return result;
                    }
                }
            }
        }

        // Otherwise cancel and re-submit (loses FIFO priority).
        cancelOrder(id);
        seenOrderIds_.erase(id);
        return submitOrder(id, side, OrderType::LIMIT, newPrice, newQuantity);
    }

    bool hasBestBid() const { return !buyBook_.empty(); }
    bool hasBestAsk() const { return !sellBook_.empty(); }
    bool isCrossed() const { return hasBestBid() && hasBestAsk() && bestBid() >= bestAsk(); }
    double bestBid() const { return buyBook_.empty() ? 0.0 : buyBook_.begin()->first; }
    double bestAsk() const { return sellBook_.empty() ? 0.0 : sellBook_.begin()->first; }
    std::size_t activeOrderCount() const { return activeOrders_.size(); }
    const std::vector<Trade> &tradeHistory() const { return tradeHistory_; }
    void clear() {
        buyBook_.clear();
        sellBook_.clear();
        activeOrders_.clear();
        seenOrderIds_.clear();
        tradeHistory_.clear();
        nextTradeId_ = 1;
    }

    std::vector<PriceLevel> bidDepth() const {
        std::vector<PriceLevel> levels;
        for (const auto &entry : buyBook_) {
            int64_t qty = 0;
            for (const auto &o : entry.second) qty += o.remaining;
            levels.push_back({entry.first, qty, entry.second.size()});
        }
        return levels;
    }

    std::vector<PriceLevel> askDepth() const {
        std::vector<PriceLevel> levels;
        for (const auto &entry : sellBook_) {
            int64_t qty = 0;
            for (const auto &o : entry.second) qty += o.remaining;
            levels.push_back({entry.first, qty, entry.second.size()});
        }
        return levels;
    }

private:
    struct OrderLocation {
        Side side;
        double price;
    };

    std::map<double, std::deque<Order>, std::greater<double>> buyBook_;
    std::map<double, std::deque<Order>> sellBook_;
    std::unordered_map<int64_t, OrderLocation> activeOrders_;
    std::unordered_map<int64_t, bool> seenOrderIds_;
    std::vector<Trade> tradeHistory_;
    int64_t nextTradeId_ = 1;

    void matchBuy(Order &buy, std::vector<Trade> &outTrades) {
        while (buy.remaining > 0 && !sellBook_.empty()) {
            auto bestSell = sellBook_.begin();
            if (buy.type == OrderType::LIMIT && buy.price < bestSell->first) {
                break;
            }
            auto &q = bestSell->second;
            while (buy.remaining > 0 && !q.empty()) {
                Order &sell = q.front();
                int64_t traded = std::min(buy.remaining, sell.remaining);
                Trade t{nextTradeId_++, buy.id, sell.id, sell.price, traded};
                outTrades.push_back(t);
                tradeHistory_.push_back(t);

                buy.remaining -= traded;
                sell.remaining -= traded;

                if (sell.remaining == 0) {
                    activeOrders_.erase(sell.id);
                    q.pop_front();
                }
            }
            if (q.empty()) {
                sellBook_.erase(bestSell);
            }
        }
    }

    void matchSell(Order &sell, std::vector<Trade> &outTrades) {
        while (sell.remaining > 0 && !buyBook_.empty()) {
            auto bestBuy = buyBook_.begin();
            if (sell.type == OrderType::LIMIT && sell.price > bestBuy->first) {
                break;
            }
            auto &q = bestBuy->second;
            while (sell.remaining > 0 && !q.empty()) {
                Order &buy = q.front();
                int64_t traded = std::min(sell.remaining, buy.remaining);
                Trade t{nextTradeId_++, buy.id, sell.id, buy.price, traded};
                outTrades.push_back(t);
                tradeHistory_.push_back(t);

                sell.remaining -= traded;
                buy.remaining -= traded;

                if (buy.remaining == 0) {
                    activeOrders_.erase(buy.id);
                    q.pop_front();
                }
            }
            if (q.empty()) {
                buyBook_.erase(bestBuy);
            }
        }
    }
};

}  // namespace paradox::exchange
