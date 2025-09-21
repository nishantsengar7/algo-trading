"""
app.py - Minimal Algo Trading Backend in Flask
Features:
- Historical data fetch via yfinance
- Two strategies: Moving Average Crossover (SMA) and RSI
- Backtesting engine (historical)
- Paper trading simulator (pseudo-live using polling)
- SQLite DB for trades & portfolio logs (SQLAlchemy)
- REST endpoints to trigger backtest / start paper trading / view results
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
import pandas as pd
import numpy as np
import yfinance as yf
import threading
import time
from datetime import datetime

# App + Database configuration

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///trading_demo.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
CORS(app)

# Database models

class Trade(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.String, nullable=False)
    symbol = db.Column(db.String, nullable=False)
    action = db.Column(db.String, nullable=False)  # BUY or SELL
    price = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Float, nullable=False)
    strategy = db.Column(db.String, nullable=False)

class PortfolioLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.String, nullable=False)
    cash = db.Column(db.Float, nullable=False)
    equity = db.Column(db.Float, nullable=False)

# Initialize DB
with app.app_context():
    db.create_all()


# Utilities: Indicators

def sma(series: pd.Series, window: int):
    return series.rolling(window=window).mean()

def ema(series: pd.Series, window: int):
    return series.ewm(span=window, adjust=False).mean()

def compute_rsi(close: pd.Series, period: int = 14):
    # Classic RSI implementation
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -1 * delta.clip(upper=0)
    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()
    rs = avg_gain / (avg_loss + 1e-9)
    rsi = 100 - (100 / (1 + rs))
    return rsi


# Data fetchers

def get_historical_yf(symbol: str, start: str, end: str, interval: str = '1d') -> pd.DataFrame:
    """
    Returns DataFrame with columns: ['Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume']
    start/end format: 'YYYY-MM-DD'
    """
    ticker = yf.Ticker(symbol)
    df = ticker.history(start=start, end=end, interval=interval)
    if df.empty:
        raise ValueError("No data returned for symbol/time range.")
    df = df.dropna()
    return df

def get_latest_price_yf(symbol: str) -> float:
    # quick live quote using yfinance (note: not websocket)
    ticker = yf.Ticker(symbol)
    d = ticker.history(period='1d', interval='1m')
    if d.empty:
        raise ValueError("No live data")
    latest = d['Close'].iloc[-1]
    return float(latest)


# Strategy implementations

def ma_crossover_signals(df: pd.DataFrame, short_window: int = 20, long_window: int = 50):
    """
    Returns dataframe with 'signal' column: 1 for buy, -1 for sell, 0 for hold
    Simple rule:
      - Buy: short_ma crosses above long_ma
      - Sell: short_ma crosses below long_ma
    """
    data = df.copy()
    data['ma_short'] = sma(data['Close'], short_window)
    data['ma_long'] = sma(data['Close'], long_window)
    data['signal'] = 0
    data['prev_short'] = data['ma_short'].shift(1)
    data['prev_long'] = data['ma_long'].shift(1)

    buy_mask = (data['prev_short'] <= data['prev_long']) & (data['ma_short'] > data['ma_long'])
    sell_mask = (data['prev_short'] >= data['prev_long']) & (data['ma_short'] < data['ma_long'])

    data.loc[buy_mask, 'signal'] = 1
    data.loc[sell_mask, 'signal'] = -1

    return data[['Open', 'High', 'Low', 'Close', 'Volume', 'ma_short', 'ma_long', 'signal']]

def rsi_signals(df: pd.DataFrame, period: int = 14, oversold: int = 30, overbought: int = 70):
    """
    RSI simple threshold strategy:
      - Buy when RSI crosses above oversold level (from below)
      - Sell when RSI crosses below overbought level (from above)
    """
    data = df.copy()
    data['rsi'] = compute_rsi(data['Close'], period)
    data['prev_rsi'] = data['rsi'].shift(1)
    data['signal'] = 0

    buy_mask = (data['prev_rsi'] < oversold) & (data['rsi'] >= oversold)
    sell_mask = (data['prev_rsi'] > overbought) & (data['rsi'] <= overbought)

    data.loc[buy_mask, 'signal'] = 1
    data.loc[sell_mask, 'signal'] = -1

    return data[['Open', 'High', 'Low', 'Close', 'Volume', 'rsi', 'signal']]


# Backtest engine (historical)

def run_backtest(df: pd.DataFrame, signals_column: str = 'signal', initial_cash: float = 10000, position_size_pct: float = 0.1):
    """
    Very simple backtest:
    - When signal==1, buy with position_size_pct of cash (market order at close price)
    - When signal==-1, sell entire position (market order)
    - No leverage, no slippage for simplicity
    Returns: trades list and equity history DataFrame
    """
    cash = initial_cash
    position_qty = 0.0
    position_entry_price = None
    trades = []
    equity_history = []

    for idx, row in df.iterrows():
        price = float(row['Close'])
        sig = int(row.get(signals_column, 0))

        # Execute buy
        if sig == 1 and cash > 0:
            allocation = cash * position_size_pct
            qty = allocation / price
            if qty <= 0:
                continue
            cash -= qty * price
            position_qty += qty
            position_entry_price = price
            trades.append({
                'timestamp': idx.strftime('%Y-%m-%d %H:%M:%S') if isinstance(idx, pd.Timestamp) else str(idx),
                'action': 'BUY',
                'price': price,
                'quantity': qty
            })

        # Execute sell (close entire position)
        elif sig == -1 and position_qty > 0:
            cash += position_qty * price
            trades.append({
                'timestamp': idx.strftime('%Y-%m-%d %H:%M:%S') if isinstance(idx, pd.Timestamp) else str(idx),
                'action': 'SELL',
                'price': price,
                'quantity': position_qty
            })
            position_qty = 0.0
            position_entry_price = None

        # compute current equity
        equity = cash + position_qty * price
        equity_history.append({
            'timestamp': idx.strftime('%Y-%m-%d %H:%M:%S') if isinstance(idx, pd.Timestamp) else str(idx),
            'cash': cash,
            'position_qty': position_qty,
            'last_price': price,
            'equity': equity
        })

    equity_df = pd.DataFrame(equity_history)
    return trades, equity_df


# Paper trading (pseudo-live) manager

class PaperTrader:
    def _init_(self):
        self.running = False
        self.thread = None
        self.lock = threading.Lock()
        # in-memory portfolio
        self.cash = 10000.0
        self.position_qty = 0.0
        self.symbol = None
        self.strategy = None
        self.params = {}
        self.history = []  # local equity history

    def start(self, symbol: str, strategy_name: str, params: dict = None):
        if self.running:
            raise RuntimeError("Paper trader already running")
        self.symbol = symbol
        self.strategy = strategy_name
        self.params = params or {}
        self.running = True
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def stop(self):
        if not self.running:
            return
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)

    def _run_loop(self):
        # Polling live-ish data every N seconds. Uses yfinance 1m data if available.
        poll_interval = self.params.get('poll_interval', 30)  # seconds
        size_pct = self.params.get('position_size_pct', 0.1)
        while self.running:
            try:
                df = yf.Ticker(self.symbol).history(period='7d', interval='1m')
                if df.empty:
                    time.sleep(poll_interval)
                    continue
                # use last 200 points for indicators
                recent = df.tail(300).copy()
                if self.strategy == 'ma':
                    signals_df = ma_crossover_signals(recent, short_window=self.params.get('short', 20),
                                                      long_window=self.params.get('long', 50))
                elif self.strategy == 'rsi':
                    signals_df = rsi_signals(recent, period=self.params.get('rsi_period', 14),
                                             oversold=self.params.get('oversold', 30),
                                             overbought=self.params.get('overbought', 70))
                else:
                    # default: no-op
                    signals_df = recent
                    signals_df['signal'] = 0

                latest = signals_df.iloc[-1]
                sig = int(latest.get('signal', 0))
                price = float(latest['Close'])

                with self.lock:
                    if sig == 1 and self.cash > 0:
                        allocation = self.cash * size_pct
                        qty = allocation / price
                        if qty > 0:
                            self.cash -= qty * price
                            self.position_qty += qty
                            ts = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
                            self.history.append({'timestamp': ts, 'action': 'BUY', 'price': price, 'qty': qty, 'strategy': self.strategy})
                            # store trade in DB
                            t = Trade(timestamp=ts, symbol=self.symbol, action='BUY', price=price, quantity=qty, strategy=self.strategy)
                            db.session.add(t)
                            db.session.commit()
                    elif sig == -1 and self.position_qty > 0:
                        qty = self.position_qty
                        self.cash += qty * price
                        self.position_qty = 0.0
                        ts = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
                        self.history.append({'timestamp': ts, 'action': 'SELL', 'price': price, 'qty': qty, 'strategy': self.strategy})
                        # store trade in DB
                        t = Trade(timestamp=ts, symbol=self.symbol, action='SELL', price=price, quantity=qty, strategy=self.strategy)
                        db.session.add(t)
                        db.session.commit()

                    # log equity
                    equity = self.cash + self.position_qty * price
                    log = PortfolioLog(timestamp=datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S'), cash=self.cash, equity=equity)
                    db.session.add(log)
                    db.session.commit()

            except Exception as e:
                print("Paper trader error:", e)
            time.sleep(poll_interval)

paper_trader = PaperTrader()


# REST API endpoints

@app.route('/')
def index():
    return jsonify({'message': 'Algo Trading Demo Backend'})

@app.route('/historical', methods=['GET'])
def api_historical():
    """
    GET /historical?symbol=MSFT&start=2023-01-01&end=2024-01-01&interval=1d
    """
    symbol = request.args.get('symbol', 'AAPL')
    start = request.args.get('start', None)
    end = request.args.get('end', None)
    interval = request.args.get('interval', '1d')
    if not start or not end:
        return jsonify({'error': 'start and end parameters required (YYYY-MM-DD)'}), 400
    try:
        df = get_historical_yf(symbol, start, end, interval)
        # return minimal columns and convert index to string
        df_out = df[['Open', 'High', 'Low', 'Close', 'Volume']].copy()
        df_out.index = df_out.index.astype(str)
        return df_out.reset_index().rename(columns={'index':'timestamp'}).to_json(orient='records')
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/backtest', methods=['POST'])
def api_backtest():
    """
    JSON body:
    {
      "symbol": "AAPL",
      "start": "2023-01-01",
      "end": "2024-01-01",
      "strategy": "ma" or "rsi",
      "params": { ... },
      "initial_cash": 10000
    }
    """
    payload = request.get_json(force=True)
    symbol = payload.get('symbol', 'AAPL')
    start = payload.get('start')
    end = payload.get('end')
    strategy = payload.get('strategy', 'ma')
    params = payload.get('params', {})
    initial_cash = float(payload.get('initial_cash', 10000))

    # validation
    if not start or not end:
        return jsonify({'error': 'start and end required'}), 400

    try:
        df = get_historical_yf(symbol, start, end, interval='1d')
        if strategy == 'ma':
            short = int(params.get('short', 20))
            long = int(params.get('long', 50))
            sig_df = ma_crossover_signals(df, short_window=short, long_window=long)
            trades, equity_df = run_backtest(sig_df, signals_column='signal', initial_cash=initial_cash, position_size_pct=float(params.get('position_size_pct', 0.1)))
        elif strategy == 'rsi':
            period = int(params.get('period', 14))
            oversold = int(params.get('oversold', 30))
            overbought = int(params.get('overbought', 70))
            sig_df = rsi_signals(df, period=period, oversold=oversold, overbought=overbought)
            trades, equity_df = run_backtest(sig_df, signals_column='signal', initial_cash=initial_cash, position_size_pct=float(params.get('position_size_pct', 0.1)))
        else:
            return jsonify({'error': 'unknown strategy'}), 400

        # return trades & equity history
        return jsonify({
            'symbol': symbol,
            'strategy': strategy,
            'trades': trades,
            'equity_history': equity_df.to_dict(orient='records')
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
@app.route('/api/strategy/<symbol>', methods=['GET'])
def get_strategy(symbol):
    # Fetch recent historical data for the symbol (e.g., last 60 days)
    try:
        data = get_historical_yf(symbol, start=(datetime.utcnow() - pd.Timedelta(days=60)).strftime('%Y-%m-%d'),
                                 end=datetime.utcnow().strftime('%Y-%m-%d'), interval='1d')
    except Exception as e:
        return jsonify({"error": f"No data found for {symbol}: {str(e)}"}), 404

    if data.empty:
        return jsonify({"error": f"No data found for {symbol}"}), 404

    # Example: run both strategies and return their signals
    ma_results = ma_crossover_signals(data).tail(1).to_dict(orient='records')[0]
    rsi_results = rsi_signals(data).tail(1).to_dict(orient='records')[0]
    results = {
        "ma": ma_results,
        "rsi": rsi_results
    }
    return jsonify({
        "symbol": symbol,
        "results": results
    })
@app.route('/paper/start', methods=['POST'])
def api_paper_start():
    """
    Start paper trading (pseudo-live)
    JSON:
    {
      "symbol": "AAPL",
      "strategy": "ma" or "rsi",
      "params": {"poll_interval": 30, ...}
    }
    """
    payload = request.get_json(force=True)
    symbol = payload.get('symbol', 'AAPL')
    strategy = payload.get('strategy', 'ma')
    params = payload.get('params', {})

    try:
        paper_trader.start(symbol, strategy, params)
        return jsonify({'status': 'started', 'symbol': symbol, 'strategy': strategy})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/paper/stop', methods=['POST'])
def api_paper_stop():
    paper_trader.stop()
    return jsonify({'status': 'stopped'})

@app.route('/paper/status', methods=['GET'])
def api_paper_status():
    with paper_trader.lock:
        return jsonify({
            'running': paper_trader.running,
            'cash': paper_trader.cash,
            'position_qty': paper_trader.position_qty,
            'symbol': paper_trader.symbol,
            'strategy': paper_trader.strategy,
            'history': paper_trader.history[-50:]  # last 50 entries
        })

@app.route('/trades', methods=['GET'])
def api_trades():
    # return all trades from DB
    trades = Trade.query.order_by(Trade.id.desc()).limit(200).all()
    out = []
    for t in trades:
        out.append({
            'id': t.id,
            'timestamp': t.timestamp,
            'symbol': t.symbol,
            'action': t.action,
            'price': t.price,
            'quantity': t.quantity,
            'strategy': t.strategy
        })
    return jsonify(out)

@app.route('/portfolio/logs', methods=['GET'])
def api_portfolio_logs():
    logs = PortfolioLog.query.order_by(PortfolioLog.id.desc()).limit(500).all()
    out = []
    for l in logs:
        out.append({'timestamp': l.timestamp, 'cash': l.cash, 'equity': l.equity})
    return jsonify(out)

# Run the app

if __name__ == '__main__':
    app.run(port=5000, debug=True)