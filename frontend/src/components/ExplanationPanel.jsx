
export default function ExplanationPanel({ explanation, gap, volatility }) {
  if (!explanation) return null;

  const { summary, dominantFactors, rulesFired, caveats } = explanation;

  return (
    <div className="explanation-section">
      <div className="section-title">📝 Decision Explanation</div>
      <div className="explanation-card fade-in">
        {/* Summary */}
        <div className="explanation-summary">{summary}</div>

        <div className="explanation-columns">
          {/* Dominant Factors */}
          <div className="explanation-block">
            <div className="explanation-block-title">Top Contributors</div>
            {dominantFactors && dominantFactors.map((factor, idx) => (
              <div className="factor-item" key={idx}>
                <span className="factor-name">
                  {idx + 1}. {factor.indicator}
                </span>
                <span className={`factor-value ${factor.contribution >= 0 ? 'positive' : 'negative'}`}>
                  {factor.pctChange >= 0 ? '+' : ''}{factor.pctChange?.toFixed(2)}%
                  {' · '}signal {factor.signal >= 0 ? '+' : ''}{factor.signal?.toFixed(2)}
                </span>
              </div>
            ))}

            {/* Gap Info */}
            {gap && gap.label !== 'N/A' && (
              <div className="gap-banner" style={{ marginTop: 'var(--gap-md)' }}>
                <span className="gap-label">
                  🕐 Gap at Open: {gap.label.replace(/_/g, ' ')}
                </span>
                <span className={`gap-value ${gap.pct >= 0 ? 'positive' : 'negative'}`}
                  style={{ color: gap.pct >= 0 ? 'var(--green)' : 'var(--red)' }}>
                  {gap.pct >= 0 ? '+' : ''}{gap.pct?.toFixed(2)}%
                </span>
              </div>
            )}

            {/* VIX info */}
            {volatility && (
              <div className="gap-banner" style={{ marginTop: 'var(--gap-sm)' }}>
                <span className="gap-label">VIX</span>
                <span className="gap-value" style={{ color: 'var(--text-secondary)' }}>
                  CBOE: {volatility.cboeVix?.toFixed(1)} · India (est): {volatility.indiaVix?.toFixed(1)}
                  {volatility.penalty > 0 && ` · ⚠️ -${volatility.penalty}`}
                </span>
              </div>
            )}
          </div>

          {/* Rules Fired */}
          <div className="explanation-block">
            <div className="explanation-block-title">Rules Evaluated</div>
            {rulesFired && rulesFired.map((rule, idx) => (
              <div className="rule-item" key={idx}>
                <span className="rule-icon">
                  {rule.result === 'PASS' || rule.result === 'ALLOWED' || rule.result === 'BULLISH' || rule.result === 'BEARISH'
                    ? '✅'
                    : rule.result === 'BLOCKED'
                    ? '🚫'
                    : 'ℹ️'}
                </span>
                <span>
                  <strong>{rule.rule.replace(/_/g, ' ')}:</strong>{' '}
                  {rule.detail}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Caveats */}
        {caveats && caveats.length > 0 && (
          <div className="caveats-list">
            {caveats.map((caveat, idx) => (
              <div className="caveat-item" key={idx}>
                <span>⚠️</span>
                <span>{caveat}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
