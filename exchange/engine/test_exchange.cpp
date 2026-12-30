#include "order_book.hpp"
#include <cassert>
#include <cmath>
#include <iostream>

using namespace paradox::exchange;

static void testLimitFifoAndPartialFill() {
    OrderBook book;
    auto r1 = book.submitOrder(1, Side::SELL, OrderType::LIMIT, 100.50, 10);
    auto r2 = book.submitOrder(2, Side::SELL, OrderType::LIMIT, 100.50, 15);
    assert(r1.status == OrderStatus::NEW);
    assert(r2.status == OrderStatus::NEW);
    assert(book.bestAsk() == 100.50);

    // Buy 18 at 101.00 -> should fill order 1 completely (10) and 8 of order 2
    auto r3 = book.submitOrder(3, Side::BUY, OrderType::LIMIT, 101.00, 18);
    assert(r3.status == OrderStatus::FILLED);
    assert(r3.filled_quantity == 18);
    assert(r3.trades.size() == 2);
    assert(r3.trades[0].sell_order_id == 1 && r3.trades[0].quantity == 10);
    assert(r3.trades[1].sell_order_id == 2 && r3.trades[1].quantity == 8);
    assert(book.activeOrderCount() == 1);
    assert(book.askDepth()[0].total_quantity == 7);
}

static void testMarketOrderAndCancel() {
    OrderBook book;
    book.submitOrder(10, Side::SELL, OrderType::LIMIT, 200.0, 5);
    book.submitOrder(11, Side::SELL, OrderType::LIMIT, 205.0, 5);

    // Market buy 12 -> fills 5@200, 5@205, cancels remaining 2
    auto m1 = book.submitOrder(12, Side::BUY, OrderType::MARKET, 0.0, 12);
    assert(m1.status == OrderStatus::PARTIALLY_FILLED);
    assert(m1.filled_quantity == 10);
    assert(m1.remaining_quantity == 2);
    assert(book.activeOrderCount() == 0);

    // Market buy on empty book -> cancelled
    auto m2 = book.submitOrder(13, Side::BUY, OrderType::MARKET, 0.0, 5);
    assert(m2.status == OrderStatus::CANCELLED);
    assert(m2.filled_quantity == 0);
}

static void testCancelModifyAndRejections() {
    OrderBook book;
    book.submitOrder(100, Side::BUY, OrderType::LIMIT, 50.0, 10);
    book.submitOrder(101, Side::BUY, OrderType::LIMIT, 50.0, 10);

    // Duplicate ID rejected
    auto dup = book.submitOrder(100, Side::BUY, OrderType::LIMIT, 50.0, 5);
    assert(dup.status == OrderStatus::REJECTED);

    // Invalid price/qty rejected
    auto bad = book.submitOrder(102, Side::BUY, OrderType::LIMIT, -1.0, 5);
    assert(bad.status == OrderStatus::REJECTED);

    // Modify quantity down at same price preserves FIFO
    auto mod1 = book.modifyOrder(100, 50.0, 6);
    assert(mod1.remaining_quantity == 6);

    // Sell 6 at 50 -> must match order 100 first
    auto s1 = book.submitOrder(103, Side::SELL, OrderType::LIMIT, 50.0, 6);
    assert(s1.trades.size() == 1);
    assert(s1.trades[0].buy_order_id == 100);

    // Cancel remaining order 101
    assert(book.cancelOrder(101) == true);
    assert(book.cancelOrder(101) == false);
    assert(book.activeOrderCount() == 0);
}

static void testStressAndInvariants() {
    OrderBook book;
    for (int64_t i = 1; i <= 5000; ++i) {
        Side side = (i % 2 == 0) ? Side::BUY : Side::SELL;
        OrderType type = (i % 17 == 0) ? OrderType::MARKET : OrderType::LIMIT;
        double px = 100.0 + static_cast<double>((i * 7) % 15) * 0.5;
        int64_t qty = 1 + (i % 20);
        book.submitOrder(i, side, type, px, qty);

        if (i % 5 == 0 && i > 10) {
            book.cancelOrder(i - 4);
        }
        if (i % 11 == 0 && i > 20) {
            book.modifyOrder(i - 2, px + 0.5, 3);
        }

        assert(!book.isCrossed());
        std::size_t depthCount = 0;
        for (const auto &lvl : book.bidDepth()) {
            assert(lvl.total_quantity > 0);
            depthCount += lvl.order_count;
        }
        for (const auto &lvl : book.askDepth()) {
            assert(lvl.total_quantity > 0);
            depthCount += lvl.order_count;
        }
        assert(depthCount == book.activeOrderCount());
    }
    assert(!book.tradeHistory().empty());
}

int main() {
    testLimitFifoAndPartialFill();
    testMarketOrderAndCancel();
    testCancelModifyAndRejections();
    testStressAndInvariants();
    std::cout << "EXCHANGE ENGINE TESTS: ALL PASSED (4 suites)\n";
    return 0;
}
