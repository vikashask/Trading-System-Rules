
export default function PermissionBadge({ permission }) {
  const isAllowed = permission === 'ALLOWED';

  return (
    <div className="card permission-card fade-in">
      <div className="card-label">Trade Permission</div>
      <div className={`permission-badge ${isAllowed ? 'allowed' : 'not-allowed'}`}>
        <span className="permission-icon">{isAllowed ? '✅' : '🚫'}</span>
        <span>{isAllowed ? 'ALLOWED' : 'NOT ALLOWED'}</span>
      </div>
    </div>
  );
}
