FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends g++ && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN python -m pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONPATH=/app

# Compile C++17 backtester CLI and tests
RUN g++ -std=c++17 -O2 -Wall -Wextra \
    backtester/engine/main.cpp \
    -o backtester/engine/backtester_cli

RUN g++ -std=c++17 -O2 -Wall -Wextra \
    backtester/engine/test_backtester.cpp \
    -o backtester/engine/test_backtester

# Compile C++17 exchange engine tests
RUN g++ -std=c++17 -O2 -Wall -Wextra \
    exchange/engine/test_exchange.cpp \
    -o exchange/engine/test_exchange

# Run automated test suites
RUN python -m pytest -q
RUN ./backtester/engine/test_backtester
RUN ./exchange/engine/test_exchange

CMD ["python", "-m", "pytest", "-q"]
