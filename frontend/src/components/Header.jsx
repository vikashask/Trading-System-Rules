import React from 'react';

export default function Header({ sessionWindow, isMarketOpen }) {
  const [time, setTime] = React.useState(new Date());

  React.useEffect(() => {
    const timer = setInterval(() => setTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const formatTime = (date) => {
    return date.toLocaleTimeString('en-IN', {
      timeZone: 'Asia/Kolkata',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: true,
    });
  };

  const formatWindowName = (name) => {
    if (!name) return 'Loading…';
    return name.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
  };

  return (
    <header className="header">
      <div className="header-left">
        <div className="header-logo">📈</div>
        <h1 className="header-title">India Intraday Global Sentiment</h1>
      </div>
      <div className="header-right">
        <div className="session-badge">
          <span className={`session-dot ${isMarketOpen ? '' : 'off'}`}></span>
          <span>{formatWindowName(sessionWindow)}</span>
          <span>·</span>
          <span>{isMarketOpen ? 'Market Open' : 'Market Closed'}</span>
        </div>
        <div className="clock">{formatTime(time)} IST</div>
      </div>
    </header>
  );
}
