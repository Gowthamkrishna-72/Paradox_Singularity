
#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
#include <iomanip>
#include <vector>
#include <cmath>

using namespace std;

// Store stock information for each trading day
struct StockData {
    string date;
    double open;
    double close;
};

int main() 
{

    // Initial trading settings
    double cash = 1000.00;
    int shares = 0;
    double feeRate = 0.001;
    int buyQuantity = 5;

    // Open CSV file
    ifstream file("lab_prices.csv");

    if (!file.is_open()) {
        cerr << "Error: Cannot open lab_prices.csv" << endl;
        return 1;
    }

    vector<StockData> prices;
    string line;

    // Skip header
    getline(file, line);

    // Read CSV data
    while (getline(file, line)) {

        if (line.empty()) {
            continue;
        }

        stringstream ss(line);

        StockData day;
        string openPrice, closePrice;

        if (!getline(ss, day.date, ',') ||
            !getline(ss, openPrice, ',') ||
            !getline(ss, closePrice, ',')) {

            cerr << "Error: Invalid CSV row" << endl;
            return 1;
        }

        try {
            size_t pos1, pos2;

            day.open = stod(openPrice, &pos1);
            day.close = stod(closePrice, &pos2);

            if (pos1 != openPrice.size() ||
                pos2 != closePrice.size() ||
                !isfinite(day.open) ||
                !isfinite(day.close) ||
                day.open <= 0 ||
                day.close <= 0) {

                cerr << "Error: Invalid stock price" << endl;
                return 1;
            }

        } catch (...) {
            cerr << "Error: Invalid price in CSV" << endl;
            return 1;
        }

        prices.push_back(day);
    }

    file.close();

    // Validate number of trading days
    if (prices.size() != 5) {
        cerr << "Error: Expected exactly 5 trading days" << endl;
        return 1;
    }

    // Validate distinct dates
    for (int i = 0; i < 5; i++) {
        for (int j = i + 1; j < 5; j++) {
            if (prices[i].date == prices[j].date) {
                cerr << "Error: Duplicate trading date" << endl;
                return 1;
            }
        }
    }

    // Display results
    cout << fixed << setprecision(2);

    cout << "\n====================================\n";
    cout << "       SINGULARITY BACKTESTER       \n";
    cout << "====================================\n";

    cout << "\nInitial Cash: " << cash << endl;
    cout << "Transaction Fee: " << feeRate * 100 << "%\n";

    cout << "\n";
    cout << left << setw(15) << "DATE"
         << right << setw(12) << "CASH"
         << setw(10) << "SHARES"
         << setw(12) << "EQUITY" << endl;

    cout << "-----------------------------------------------\n";

    // Process each trading day
    for (int i = 0; i < 5; i++) {

        double transactionAmount = 0;
        double fee = 0;

        // Day 2: Buy 5 shares at opening price
        if (i == 1) {

            transactionAmount = buyQuantity * prices[i].open;
            fee = transactionAmount * feeRate;

            if (cash < transactionAmount + fee) {
                cerr << "Error: Insufficient cash to buy shares" << endl;
                return 1;
            }

            cash -= transactionAmount + fee;
            shares += buyQuantity;

            cout << "\nBUY: " << buyQuantity
                 << " shares at " << prices[i].open
                 << ", Fee: " << fee << endl;
        }

        // Day 5: Sell all shares at opening price
        if (i == 4) {

            transactionAmount = shares * prices[i].open;
            fee = transactionAmount * feeRate;

            cash += transactionAmount - fee;

            cout << "SELL: " << shares
                 << " shares at " << prices[i].open
                 << ", Fee: " << fee << endl;

            shares = 0;
        }

        // Calculate daily equity using closing price
        double equity = cash + (shares * prices[i].close);

        // Display daily account information
        cout << left << setw(15) << prices[i].date
             << right << setw(12) << cash
             << setw(10) << shares
             << setw(12) << equity << endl;
    }

    // Calculate final performance
    double initialCash = 1000.00;
    double finalEquity = cash;
    double profit = finalEquity - initialCash;

    double returnPercentage =
        (profit / initialCash) * 100.0;

    cout << "\n====================================\n";
    cout << "          FINAL REPORT              \n";
    cout << "====================================\n";

    cout << "Initial Cash : " << initialCash << endl;
    cout << "Final Cash   : " << cash << endl;
    cout << "Final Shares : " << shares << endl;
    cout << "Final Equity : " << finalEquity << endl;
    cout << "Profit       : " << profit << endl;
    cout << "Return       : " << returnPercentage << "%\n";

    cout << "====================================\n";

    return 0;
}
