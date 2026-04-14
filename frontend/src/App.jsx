import { useCallback, useEffect, useState } from 'react';
import BiasGauge from './components/BiasGauge.jsx';
import ConfidenceBar from './components/ConfidenceBar.jsx';
import ExplanationPanel from './components/ExplanationPanel.jsx';
import Header from './components/Header.jsx';
import IndicatorGrid from './components/IndicatorGrid.jsx';
import PermissionBadge from './components/PermissionBadge.jsx';
import StrategyCard from './components/StrategyCard.jsx';

const API_BASE = '/api/v1';
const POLL_INTERVAL = 60000; // 60s frontend poll fallback

export default function App() {
  const [sentiment, setSentiment] = useState(null);
  const [intraday, setIntraday] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [secondsAgo, setSecondsAgo] = useState(0);

  // Fetch both sentiment (legacy) and intraday decision
  const fetchData = useCallback(async () => {
    try {
      const [sentRes, intradayRes] = await Promise.all([
        fetch(`${API_BASE}/sentiment`),
        fetch(`${API_BASE}/intraday-decision`),
      ]);

      if (!sentRes.ok) throw new Error(`Sentiment HTTP ${sentRes.status}`);
      const sentData = await sentRes.json();
      setSentiment(sentData);

      if (intradayRes.ok) {
        const intradayData = await intradayRes.json();
        setIntraday(intradayData);
      }

      setLastUpdated(new Date());
      setError(null);
    } catch (err) {
      console.error('Failed to fetch:', err);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  // Initial fetch + polling
  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, POLL_INTERVAL);
    return () => clearInterval(interval);
  }, [fetchData]);

  // "X seconds ago" counter
  useEffect(() => {
    const timer = setInterval(() => {
      if (lastUpdated) {
        setSecondsAgo(Math.floor((Date.now() - lastUpdated.getTime()) / 1000));
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [lastUpdated]);

  // Prefer intraday decision data, fallback to legacy sentiment
  const data = intraday || sentiment;
  const permission = intraday?.trade_allowed
    ? 'ALLOWED'
    : (data?.permission || 'NOT_ALLOWED');
  const bias = data?.bias || 'NEUTRAL';
  const confidence = data?.confidence || 0;

  // Determine if market is open
  const isMarketOpen = data?.sessionWindow &&
    !['OFF_MARKET', 'OFF_MARKET_EVE', 'PRE_OPEN', 'POST_CLOSE',
      'Market not yet open', 'Close proximity'].some(
      kw => (data.sessionWindow || '').includes(kw)
    );

  // Loading state
  if (loading) {
    return (
      <div className="loading-screen">
        <div className="loading-spinner" />
        <div className="loading-text">Fetching global market data…</div>
      </div>
    );
  }

  return (
    <div>
      <Header
        sessionWindow={data?.sessionWindow}
        isMarketOpen={isMarketOpen}
      />

      <main className="dashboard">
        {/* Error Banner */}
        {error && (
          <div className="error-banner">
            <span>⚠️</span>
            <span>Connection error: {error}. Retrying…</span>
          </div>
        )}

        {/* Decision Row: Permission | Bias | Confidence */}
        <div className="decision-row">
          <PermissionBadge permission={permission} />
          <BiasGauge bias={bias} />
          <ConfidenceBar confidence={confidence} />
        </div>

        {/* Strategy + Risk (new from intraday decision) */}
        {intraday && (
          <StrategyCard
            strategy={intraday.strategy}
            riskLevel={intraday.risk_level}
            bias={intraday.bias}
            noTradeReasons={intraday.no_trade_reasons}
          />
        )}

        {/* Indicator Grid */}
        <IndicatorGrid indicators={data?.indicators || []} />

        {/* Explanation Panel — supports both old and new format */}
        {intraday ? (
          <div className="explanation-section">
            <div className="section-title">📝 Decision Explanation</div>
            <div className="explanation-card fade-in">
              <pre className="explanation-pre">{intraday.explanation}</pre>
              {intraday.rules_fired && (
                <div className="explanation-block" style={{ marginTop: 'var(--gap-md)' }}>
                  <div className="explanation-block-title">Rules Evaluated</div>
                  {intraday.rules_fired.map((rule, idx) => (
                    <div className="rule-item" key={idx}>
                      <span className="rule-icon">
                        {rule.result === 'PASS' || rule.result === 'BULLISH'
                          ? '✅'
                          : rule.result === 'BLOCKED'
                          ? '🚫'
                          : rule.result === 'PENALTY'
                          ? '⚠️'
                          : rule.result === 'BEARISH'
                          ? '🔴'
                          : 'ℹ️'}
                      </span>
                      <span>
                        <strong>{rule.rule.replace(/_/g, ' ')}:</strong>{' '}
                        {rule.detail}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : (
          <ExplanationPanel
            explanation={data?.explanation}
            gap={data?.gap}
            volatility={data?.volatility}
          />
        )}

        {/* Footer */}
        <footer className="footer">
          <div className="refresh-info">
            <span className={`status-dot ${secondsAgo > 120 ? 'stale' : ''}`} />
            <span>
              {lastUpdated
                ? `Last refreshed: ${secondsAgo}s ago`
                : 'Waiting for data…'
              }
            </span>
          </div>
          <div>
            <span style={{ opacity: 0.6 }}>India Intraday Global Sentiment · MVP v1.0</span>
          </div>
        </footer>
      </main>
    </div>
  );
}
