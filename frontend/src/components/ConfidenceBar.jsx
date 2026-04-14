
export default function ConfidenceBar({ confidence }) {
  const level = confidence >= 65 ? 'high' : confidence >= 35 ? 'medium' : 'low';

  return (
    <div className="card confidence-card fade-in">
      <div className="card-label">Confidence Score</div>
      <div className={`confidence-value ${level}`}>{confidence}</div>
      <div className="confidence-label-sub">out of 100</div>
      <div className="confidence-bar-track">
        <div
          className={`confidence-bar-fill ${level}`}
          style={{ width: `${Math.min(100, Math.max(0, confidence))}%` }}
        />
      </div>
    </div>
  );
}
