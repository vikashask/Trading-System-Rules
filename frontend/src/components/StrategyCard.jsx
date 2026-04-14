
const STRATEGY_ICONS = {
  'BUY ON DIP ABOVE VWAP': '🟢',
  'SELL ON RISE BELOW VWAP': '🔴',
  'WAIT FOR CLEAR BREAKOUT': '🟡',
  'AVOID TRADING TODAY': '🚫',
};

const RISK_COLORS = {
  LOW: 'var(--green)',
  MEDIUM: 'var(--yellow)',
  HIGH: 'var(--red)',
};

export default function StrategyCard({ strategy, riskLevel, bias, noTradeReasons }) {
  const icon = STRATEGY_ICONS[strategy] || '📋';
  const riskColor = RISK_COLORS[riskLevel] || 'var(--text-muted)';
  const isNoTrade = bias === 'NO_TRADE';

  return (
    <div className="card strategy-card fade-in">
      <div className="card-label">Strategy</div>

      <div className="strategy-display">
        <span className="strategy-icon">{icon}</span>
        <span className="strategy-text">{strategy}</span>
      </div>

      <div className="risk-badge" style={{ borderColor: riskColor, color: riskColor }}>
        Risk: {riskLevel}
      </div>

      {isNoTrade && noTradeReasons && noTradeReasons.length > 0 && (
        <div className="no-trade-reasons">
          {noTradeReasons.map((reason, idx) => (
            <div key={idx} className="no-trade-item">
              <span>⚠️</span>
              <span>{reason}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
