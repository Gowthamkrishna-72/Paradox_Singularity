#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
#include <list>
#include <set>
#include <algorithm>

using namespace std;

struct Order {
    string id;
    char side;
    int price;
    int quantity;
};

class OrderBook {
private:
    list<Order> orders;
    set<string> usedIds;

public:

    void processLimit(const string& id, char side,
                      int price, int quantity) {

        if (usedIds.count(id)) {
            cout << "REJECT " << id << '\n';
            return;
        }

        usedIds.insert(id);

        int remaining = quantity;

        while (remaining > 0) {

            auto best = orders.end();

            for (auto it = orders.begin();
                 it != orders.end(); ++it) {

                if (it->side == side)
                    continue;

                bool betterPrice = false;

                if (best == orders.end()) {
                    betterPrice = true;
                }
                else if (side == 'B') {
                    betterPrice = it->price < best->price;
                }
                else {
                    betterPrice = it->price > best->price;
                }

                if (betterPrice)
                    best = it;
            }

            if (best == orders.end())
                break;

            bool crosses =
                side == 'B'
                ? price >= best->price
                : price <= best->price;

            if (!crosses)
                break;

            int traded = min(remaining, best->quantity);

            cout << "FILL " << id << " " << best->id
                 << " " << best->price
                 << " " << traded << '\n';

            remaining -= traded;
            best->quantity -= traded;

            if (best->quantity == 0)
                orders.erase(best);
        }

        if (remaining > 0) {
            orders.push_back({id, side, price, remaining});
            cout << "REST " << id << " " << price
                 << " " << remaining << '\n';
        }
    }

    void processMarket(const string& id, char side,
                       int quantity) {

        if (usedIds.count(id)) {
            cout << "REJECT " << id << '\n';
            return;
        }

        usedIds.insert(id);

        int remaining = quantity;

        while (remaining > 0) {

            auto best = orders.end();

            for (auto it = orders.begin();
                 it != orders.end(); ++it) {

                if (it->side == side)
                    continue;

                bool betterPrice = false;

                if (best == orders.end()) {
                    betterPrice = true;
                }
                else if (side == 'B') {
                    betterPrice = it->price < best->price;
                }
                else {
                    betterPrice = it->price > best->price;
                }

                if (betterPrice)
                    best = it;
            }

            if (best == orders.end())
                break;

            int traded = min(remaining, best->quantity);

            cout << "FILL " << id << " " << best->id
                 << " " << best->price
                 << " " << traded << '\n';

            remaining -= traded;
            best->quantity -= traded;

            if (best->quantity == 0)
                orders.erase(best);
        }

        if (remaining > 0)
            cout << "EXPIRE " << id << " "
                 << remaining << '\n';
    }

    void cancel(const string& id) {

        for (auto it = orders.begin();
             it != orders.end(); ++it) {

            if (it->id == id) {

                cout << "CANCEL " << id
                     << " " << it->quantity << '\n';

                orders.erase(it);
                return;
            }
        }

        cout << "REJECT " << id << '\n';
    }

    void display() const {

        for (const auto& order : orders) {
            cout << "OPEN " << order.id << " "
                 << order.side << " "
                 << order.price << " "
                 << order.quantity << '\n';
        }
    }
};

int main() {

    ifstream file("orders.txt");

    if (!file.is_open()) {
        cerr << "ERROR: Cannot open orders.txt\n";
        return 1;
    }

    OrderBook book;
    string line;

    while (getline(file, line)) {

        if (line.empty())
            continue;

        stringstream ss(line);

        char command;

        if (!(ss >> command))
            continue;

        if (command == 'X') {

            string id, extra;

            if (!(ss >> id) || (ss >> extra)) {
                cerr << "BAD ROW: " << line << '\n';
                return 1;
            }

            book.cancel(id);
        }

        else if (command == 'L') {

            string id, extra;
            char side;
            int price, quantity;

            if (!(ss >> id >> side >> price >> quantity)
                || (ss >> extra)
                || (side != 'B' && side != 'S')
                || price <= 0 || quantity <= 0) {

                cerr << "BAD ROW: " << line << '\n';
                return 1;
            }

            book.processLimit(id, side, price, quantity);
        }

        else if (command == 'M') {

            string id, extra;
            char side;
            int price, quantity;

            if (!(ss >> id >> side >> price >> quantity)
                || (ss >> extra)
                || (side != 'B' && side != 'S')
                || price != 0 || quantity <= 0) {

                cerr << "BAD ROW: " << line << '\n';
                return 1;
            }

            book.processMarket(id, side, quantity);
        }

        else {
            cerr << "BAD ROW: " << line << '\n';
            return 1;
        }
    }

    file.close();

    book.display();

    return 0;
}