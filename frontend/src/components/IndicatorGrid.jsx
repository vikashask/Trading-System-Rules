
export default function IndicatorGrid({ indicators }) {
  if (!indicators || indicators.length === 0) {
    return (
      <div className="indicator-section">
        <div className="section-title">📊 Global Indicators</div>
        <div className="card" style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
          Waiting for data…
        </div>
      </div>
    );
  }

  const formatPrice = (price) => {
    if (price >= 10000) return price.toLocaleString('en-IN', { maximumFractionDigits: 0 });
    if (price >= 100) return price.toFixed(2);
    return price.toFixed(4);
  };

  const getChangeClass = (pctChange) => {
    if (pctChange > 0.05) return 'positive';
    if (pctChange < -0.05) return 'negative';
    return 'flat';
  };

  const getChangeArrow = (pctChange) => {
    if (pctChange > 0.05) return '↑';
    if (pctChange < -0.05) return '↓';
    return '→';
  };

  const getSignalColor = (signal) => {
    if (signal > 0) return 'var(--green)';
    if (signal < 0) return 'var(--red)';
    return 'var(--yellow)';
  };

  // Group by category
  const categories = {};
  indicators.forEach(ind => {
    const cat = ind.category || 'OTHER';
    if (!categories[cat]) categories[cat] = [];
    categories[cat].push(ind);
  });

  const categoryLabels = {
    EQUITY: '🏛️ Equities',
    COMMODITY: '🛢️ Commodities',
    CURRENCY: '💱 Currencies',
    BOND: '📜 Bonds',
    VOLATILITY: '📉 Volatility',
    OTHER: '📋 Other',
  };

  return (
    <div className="indicator-section">
      <div className="section-title">📊 Global Indicators</div>
      {Object.entries(categories).map(([category, items]) => (
        <div key={category}>
          <div style={{
            fontSize: '0.72rem',
            color: 'var(--text-muted)',
            fontWeight: 500,
            marginBottom: 'var(--gap-sm)',
            marginTop: 'var(--gap-md)',
          }}>
            {categoryLabels[category] || category}
          </div>
          <div className="indicator-grid">
            {items.map((ind) => {
              const changeClass = getChangeClass(ind.pct_change);
              const signalPercent = Math.abs(ind.signal_score || ind.signal || 0) * 50 + 50;

              return (
                <div
                  key={ind.symbol}
                  className={`indicator-card ${ind.is_stale ? 'stale' : ''} fade-in`}
                >
                  <div className="indicator-name">{ind.name}</div>
                  <div className="indicator-price">{formatPrice(ind.price)}</div>
                  <div className={`indicator-change ${changeClass}`}>
                    <span>{getChangeArrow(ind.pct_change)}</span>
                    <span>{ind.pct_change >= 0 ? '+' : ''}{ind.pct_change.toFixed(2)}%</span>
                  </div>
                  <div className="indicator-signal-bar">
                    <div
                      className="indicator-signal-fill"
                      style={{
                        width: `${signalPercent}%`,
                        background: getSignalColor(ind.signal_score || ind.signal || 0),
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
