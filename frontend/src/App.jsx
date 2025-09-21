import React, { useEffect, useState, Component } from "react";
import axios from "axios";
import { Line } from "react-chartjs-2";
import {
  Chart as ChartJS,
  LineElement,
  PointElement,
  CategoryScale,
  LinearScale,
  Tooltip,
  Legend,
} from "chart.js";

ChartJS.register(LineElement, PointElement, CategoryScale, LinearScale, Tooltip, Legend);

class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }
  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }
  componentDidCatch(error, errorInfo) {
    console.error("ErrorBoundary caught an error", error, errorInfo);
  }
  render() {
    if (this.state.hasError) {
      return <div style={{ color: "red" }}>Error: {this.state.error && this.state.error.toString()}</div>;
    }
    return this.props.children;
  }
}

function App() {
  const [symbol, setSymbol] = useState("TSLA");
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [chartData, setChartData] = useState(null);
  const [trades, setTrades] = useState([]);

  const fetchStrategy = async () => {
    try {
      const res = await axios.get(`http://127.0.0.1:5000/api/strategy/${symbol}`);
      setResult(res.data);
      setError(null);
    } catch (err) {
      setError("No data found or backend error");
      setResult(null);
    }
  };

  useEffect(() => {
    async function fetchBacktestData() {
      try {
        const payload = {
          symbol: "TSLA",
          start: "2023-01-01",
          end: "2025-01-01",
          strategy: "rsi",
          params: { short: 20, long: 50, position_size_pct: 0.1 },
          initial_cash: 10000,
        };
        const resp = await axios.post("http://127.0.0.1:5000/backtest", payload);
        const { trades, equity_history } = resp.data;

        const histResp = await axios.get(
          `http://127.0.0.1:5000/historical?symbol=AAPL&start=2023-01-01&end=2024-01-01&interval=1d`
        );
        const priceData = histResp.data;

        const labels = priceData.map((d) => d.timestamp);
        const prices = priceData.map((d) => d.Close);

        const equityMap = {};
        equity_history.forEach((e) => {
          equityMap[e.timestamp] = e.equity;
        });
        const equity = priceData.map((d) => equityMap[d.timestamp] ?? null);

        setChartData({
          labels,
          datasets: [
            {
              label: "Price",
              data: prices,
              borderColor: "blue",
              tension: 0.1,
              yAxisID: "y",
            },
            {
              label: "Equity",
              data: equity,
              borderColor: "green",
              tension: 0.1,
              yAxisID: "y1",
            },
          ],
        });

        setTrades(trades || []);
      } catch (e) {
        console.error("Error fetching backtest:", e);
        alert("Error fetching backtest. Check backend logs.");
      }
    }
    fetchBacktestData();
  }, []);

  return (
    <div style={{ width: "95%", margin: "20px auto", fontFamily: "Arial, sans-serif" }}>
      <h1>Trading Backtest</h1>
      <input
        type="text"
        value={symbol}
        onChange={(e) => setSymbol(e.target.value)}
        placeholder="Enter stock symbol"
      />
      <button onClick={fetchStrategy}>Fetch</button>

      {error && <p style={{ color: "red" }}>{error}</p>}
      {result && (
        <div>
          <h2>Results for {result.symbol}</h2>
          <pre>{JSON.stringify(result.results, null, 2)}</pre>
        </div>
      )}

      <h2>Algo Trading Demo</h2>
      {!chartData && <p>Loading charts...</p>}
      {chartData && (
        <ErrorBoundary>
          <Line
            data={chartData}
            options={{
              responsive: true,
              interaction: { mode: "index", intersect: false },
              scales: {
                y: { type: "linear", position: "left" },
                y1: { type: "linear", position: "right" },
              },
            }}
          />
        </ErrorBoundary>
      )}

      <h3>Trade Log</h3>
      <table style={{ width: "100%", borderCollapse: "collapse" }}>
        <thead>
          <tr>
            <th style={{ border: "1px solid #ddd", padding: "8px" }}>Timestamp</th>
            <th style={{ border: "1px solid #ddd", padding: "8px" }}>Action</th>
            <th style={{ border: "1px solid #ddd", padding: "8px" }}>Price</th>
            <th style={{ border: "1px solid #ddd", padding: "8px" }}>Qty</th>
          </tr>
        </thead>
        <tbody>
          {trades.length === 0 && (
            <tr>
              <td colSpan={4} style={{ padding: 10 }}>
                No trades
              </td>
            </tr>
          )}
          {trades.map((t, i) => (
            <tr key={i}>
              <td style={{ border: "1px solid #ddd", padding: "8px" }}>{t.timestamp}</td>
              <td
                style={{
                  border: "1px solid #ddd",
                  padding: "8px",
                  color: t.action === "BUY" ? "green" : "red",
                }}
              >
                {t.action}
              </td>
              <td style={{ border: "1px solid #ddd", padding: "8px" }}>
                {typeof t.price === "number" ? t.price.toFixed(2) : "N/A"}
              </td>
              <td style={{ border: "1px solid #ddd", padding: "8px" }}>
                {typeof t.quantity === "number" ? t.quantity.toFixed(6) : "N/A"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default App;
