
export default function BiasGauge({ bias }) {
  const config = {
    BULLISH: { arrow: '▲', className: 'bullish' },
    BEARISH: { arrow: '▼', className: 'bearish' },
    NEUTRAL: { arrow: '◆', className: 'neutral' },
  };

  const { arrow, className } = config[bias] || config.NEUTRAL;

  return (
    <div className="card bias-card fade-in">
      <div className="card-label">Directional Bias</div>
      <div className="bias-display">
        <span className={`bias-arrow ${className}`}>{arrow}</span>
        <span className={`bias-text ${className}`}>{bias || 'NEUTRAL'}</span>
      </div>
    </div>
  );
}
