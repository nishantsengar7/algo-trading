# Algo Trading Demo

This project is a demo of an algorithmic trading system with separate frontend and backend components.

## Project Structure

- **frontend/my-app**: React application for visualizing charts, trade logs, and strategy signals.
- **backend**: Flask API serving market data, backtesting, and paper trading functionalities.

## Features

- **Backtesting Engine**: Run historical simulations using defined strategies (Moving Average Crossover and RSI).
- **Paper Trading (Pseudo-Live)**: Simulate live trading using polling and SQLite for data persistence.
- **Multiple Strategies**: 
  - **MA Crossover**: Buy when the short moving average crosses above the long moving average; sell on the reverse.
  - **RSI Strategy**: Buy on an RSI rise above the oversold threshold; sell on a fall from the overbought threshold.
- **REST API Endpoints**: 
  - `/historical` for fetching historical data.
  - `/backtest` to run backtests.
  - `/api/strategy/<symbol>` to get strategy signals.
  - `/paper/start`, `/paper/stop`, `/paper/status` for paper trading management.
  - `/trades` and `/portfolio/logs` for viewing trade and account history.

## Setup and Installation

1. Install backend dependencies:
   - Python packages: Flask, Flask-CORS, Flask-SQLAlchemy, pandas, numpy, yfinance.
2. Install frontend dependencies:
   - Node.js packages: React, axios, chart.js, react-chartjs-2.
3. Update configuration (if needed) in `app.py` for database URI and polling parameters.

## Running the Project

- **Backend**:  
  Run the Flask app from the backend folder:
  ```bash
  python app.py
  ```
- **Frontend**:  
  Start the React app from the frontend/my-app folder:
  ```bash
  npm start
  ```

## Usage

- **Backtesting**:  
  Use the `/backtest` endpoint to run historical simulations.  
  Example Payload:
  ```json
  {
    "symbol": "AAPL",
    "start": "2023-01-01",
    "end": "2024-01-01",
    "strategy": "ma",
    "params": { "short": 20, "long": 50, "position_size_pct": 0.1 },
    "initial_cash": 10000
  }
  ```
- **Paper Trading**:  
  Start paper trading with the `/paper/start` endpoint and stop with `/paper/stop`.

## Additional Information

- Check backend logs for errors during strategy execution.
- The project currently uses SQLite for simple data persistence.
- Contribution and further improvements are welcome.
