
#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
#include <map>
#include <deque>
#include <algorithm>

using namespace std;

struct Order {
    int id;
    string type;
    int price;
    int quantity;
};

class OrderBook {

private:

    // Highest buy price gets priority.
    // FIFO is maintained using deque.
    map<int, deque<Order>, greater<int>> buyOrders;

    // Lowest sell price gets priority.
    // FIFO is maintained using deque.
    map<int, deque<Order>> sellOrders;

public:

    // Add a new BUY or SELL order.
    void addOrder(Order order) {

        if (order.type == "BUY") {

            cout << "\nNew BUY order: ID " << order.id
                 << ", Price " << order.price
                 << ", Quantity " << order.quantity << endl;

            matchBuyOrder(order);
        }

        else if (order.type == "SELL") {

            cout << "\nNew SELL order: ID " << order.id
                 << ", Price " << order.price
                 << ", Quantity " << order.quantity << endl;

            matchSellOrder(order);
        }
    }

    // Match an incoming BUY order against SELL orders.
    void matchBuyOrder(Order &buy) {

        while (buy.quantity > 0 && !sellOrders.empty()) {

            auto bestSell = sellOrders.begin();

            if (buy.price < bestSell->first)
                break;

            Order &sell = bestSell->second.front();

            int tradedQuantity =
                min(buy.quantity, sell.quantity);

            cout << "TRADE: BUY ID " << buy.id
                 << " matched with SELL ID " << sell.id
                 << " | Price: " << sell.price
                 << " | Quantity: " << tradedQuantity << endl;

            buy.quantity -= tradedQuantity;
            sell.quantity -= tradedQuantity;

            if (sell.quantity == 0) {

                bestSell->second.pop_front();

                if (bestSell->second.empty())
                    sellOrders.erase(bestSell);
            }
        }

        // Store any unfilled BUY quantity.
        if (buy.quantity > 0) {
            buyOrders[buy.price].push_back(buy);
        }
    }

    // Match an incoming SELL order against BUY orders.
    void matchSellOrder(Order &sell) {

        while (sell.quantity > 0 && !buyOrders.empty()) {

            auto bestBuy = buyOrders.begin();

            if (sell.price > bestBuy->first)
                break;

            Order &buy = bestBuy->second.front();

            int tradedQuantity =
                min(sell.quantity, buy.quantity);

            cout << "TRADE: SELL ID " << sell.id
                 << " matched with BUY ID " << buy.id
                 << " | Price: " << buy.price
                 << " | Quantity: " << tradedQuantity << endl;

            sell.quantity -= tradedQuantity;
            buy.quantity -= tradedQuantity;

            if (buy.quantity == 0) {

                bestBuy->second.pop_front();

                if (bestBuy->second.empty())
                    buyOrders.erase(bestBuy);
            }
        }

        // Store any unfilled SELL quantity.
        if (sell.quantity > 0) {
            sellOrders[sell.price].push_back(sell);
        }
    }

    // Cancel an existing order using its ID.
    void cancelOrder(int id) {

        // Search BUY orders.
        for (auto level = buyOrders.begin();
             level != buyOrders.end(); ++level) {

            auto &orders = level->second;

            for (auto it = orders.begin();
                 it != orders.end(); ++it) {

                if (it->id == id) {

                    orders.erase(it);

                    cout << "CANCELLED: BUY ID "
                         << id << endl;

                    if (orders.empty())
                        buyOrders.erase(level);

                    return;
                }
            }
        }

        // Search SELL orders.
        for (auto level = sellOrders.begin();
             level != sellOrders.end(); ++level) {

            auto &orders = level->second;

            for (auto it = orders.begin();
                 it != orders.end(); ++it) {

                if (it->id == id) {

                    orders.erase(it);

                    cout << "CANCELLED: SELL ID "
                         << id << endl;

                    if (orders.empty())
                        sellOrders.erase(level);

                    return;
                }
            }
        }

        cout << "CANCEL FAILED: Order ID "
             << id << " not found" << endl;
    }

    // Display all remaining orders.
    void displayOrderBook() {

        cout << "\n========== ORDER BOOK ==========\n";

        cout << "\nBUY ORDERS:\n";

        for (auto &level : buyOrders) {

            for (auto &order : level.second) {

                cout << "ID: " << order.id
                     << " Price: " << order.price
                     << " Quantity: " << order.quantity
                     << endl;
            }
        }

        cout << "\nSELL ORDERS:\n";

        for (auto &level : sellOrders) {

            for (auto &order : level.second) {

                cout << "ID: " << order.id
                     << " Price: " << order.price
                     << " Quantity: " << order.quantity
                     << endl;
            }
        }

        cout << "================================\n";
    }
};

int main() {

    ifstream file("orders.txt");

    if (!file.is_open()) {

        cerr << "Error: Could not open orders.txt\n";
        return 1;
    }

    OrderBook book;
    string line;

    while (getline(file, line)) {

        if (line.empty())
            continue;

        stringstream ss(line);
        string command;

        if (!(ss >> command))
            continue;

        // Process CANCEL command.
        if (command == "CANCEL") {

            int id;

            if (!(ss >> id)) {

                cerr << "Invalid CANCEL command: "
                     << line << endl;
                continue;
            }

            string extra;

            if (ss >> extra) {

                cerr << "Invalid CANCEL command: "
                     << line << endl;
                continue;
            }

            if (id <= 0) {

                cerr << "Invalid order ID: "
                     << line << endl;
                continue;
            }

            book.cancelOrder(id);
            continue;
        }

        // Process BUY and SELL commands.
        Order order;
        order.type = command;

        if (!(ss >> order.id
                 >> order.price
                 >> order.quantity)) {

            cerr << "Invalid order format: "
                 << line << endl;
            continue;
        }

        string extra;

        if (ss >> extra) {

            cerr << "Invalid order format: "
                 << line << endl;
            continue;
        }

        if (order.type != "BUY" &&
            order.type != "SELL") {

            cerr << "Invalid order type: "
                 << line << endl;
            continue;
        }

        if (order.id <= 0 ||
            order.price <= 0 ||
            order.quantity <= 0) {

            cerr << "Invalid order values: "
                 << line << endl;
            continue;
        }

        book.addOrder(order);
    }

    file.close();

    book.displayOrderBook();

    return 0;
}
