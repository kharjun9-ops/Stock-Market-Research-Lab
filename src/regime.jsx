import { useState } from 'react';
import { Activity, ArrowLeftRight, ArrowRight, ChevronDown, Shield, TrendingDown, TrendingUp } from 'lucide-react';
import { format, signed, useFeed } from './shared';

const calendar = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata',
});
const dateText = day => calendar.format(new Date(day));
const pct = value => (100 * value).toFixed(2) + '%';
const trendIcons = { Bullish: TrendingUp, Bearish: TrendingDown, Sideways: ArrowRight, Mixed: ArrowLeftRight };

function Trend({ name, trend, minMove, index = false }) {
  const Icon = trendIcons[trend?.label];
  const price = value => (index ? '' : '₹') + format(value);
  return <section>
    <h3>{name} · {index ? 'Market' : 'Stock'} regime</h3>
    {!trend ? <p>{index ? 'No matching Nifty 50 history for this session.' : 'Requires 50 completed sessions.'}</p> : <>
      <div className="regime-label" data-regime={trend.label}><Icon size={22} aria-hidden="true" />{trend.label}</div>
      <p>{trend.label === 'Sideways'
        ? `The 20-session move is under ${minMove * 100}% in either direction.`
        : trend.label === 'Mixed'
          ? 'The return, close and moving averages don’t agree on a trend.'
          : `The close and 20-session average are both ${trend.label === 'Bullish' ? 'above' : 'below'} the 50-session average.`}</p>
      <dl>
        <div><dt>20-session return</dt><dd>{signed(100 * trend.return_20, '%')}</dd></div>
        <div><dt>Closing price</dt><dd>{price(trend.close)}</dd></div>
        <div><dt>20-session average</dt><dd>{price(trend.sma20)}</dd></div>
        <div><dt>50-session average</dt><dd>{price(trend.sma50)}</dd></div>
      </dl>
    </>}
  </section>;
}

function Risk({ symbol, row }) {
  return <section>
    <h3>{symbol} · Risk</h3>
    <div className="regime-label" data-risk={row.level}><Shield size={21} aria-hidden="true" />{row.level}</div>
    <p>Risk reflects recent volatility and how far the close sits below its recent high.</p>
    <dl>
      <div><dt>Volatility · 20 sessions</dt><dd>{pct(row.annualized_volatility)}</dd></div>
      <div><dt>Downside · {Math.min(60, row.observations - 1)} sessions</dt><dd>{pct(row.downside_volatility)}</dd></div>
      <div><dt>Drawdown · {Math.min(60, row.observations)} sessions</dt><dd>{pct(row.drawdown_60_sessions)}</dd></div>
    </dl>
    <small>Both volatility measures are annualized.</small>
  </section>;
}

function Timeline({ rows, selected, onSelect, symbol }) {
  const end = rows.length - 1;
  const row = rows[selected];
  return <div className="regime-history">
    <div className="regime-caption">
      <span>Drag to explore {rows.length} sessions</span>
      <div className="regime-legend">
        {Object.keys(trendIcons).map(label => <span key={label} data-regime={label}>{label}</span>)}
        {rows.some(r => !r.regime || !r.market_regime) && <span>Unavailable</span>}
      </div>
    </div>
    <div className="regime-range">
      <div className="regime-names"><span>{symbol}</span><span>Nifty 50</span></div>
      <div className="regime-tracks" style={{ '--session-width': 100 / rows.length + '%' }}>
        {['regime', 'market_regime'].map(key => <div key={key} aria-hidden="true">
          {rows.map(r => <i key={r.as_of} data-regime={r[key]?.label} />)}
        </div>)}
        <span className="regime-cursor" style={{ left: (selected + .5) / rows.length * 100 + '%' }} />
        <input type="range" min="0" max={end} value={selected}
          aria-label="Review regime and risk by trading session"
          aria-valuetext={`${dateText(row.as_of)}, ${symbol} ${row.regime?.label || 'unavailable'}, Nifty 50 ${row.market_regime?.label || 'unavailable'}, ${row.level} risk`}
          onChange={event => onSelect(rows[event.target.value].as_of)} />
      </div>
      <div className="regime-dates"><span>{dateText(rows[0].as_of)}</span><span>{dateText(rows[end].as_of)}</span></div>
    </div>
  </div>;
}

export default function RegimePanel({ symbol }) {
  const { data, error } = useFeed(`/api/stocks/${encodeURIComponent(symbol)}/risk`, 120_000);
  const [day, setDay] = useState(null);
  const rows = data?.as_of ? [...data.earlier, data] : [];
  const chosen = rows.findIndex(row => row.as_of === day);
  const selected = chosen < 0 ? rows.length - 1 : chosen;
  const row = rows[selected];
  const past = row && row !== data;
  return <section className="panel regime-panel" aria-label="Regime and risk detection">
    <div className="regime-heading">
      <div className="panel-title"><span className="panel-icon"><Activity size={17} /></span><h2>Regime &amp; risk</h2></div>
      {row && <div className="regime-date">
        <span>{past ? 'Reviewing' : error || data.cached ? 'Cached close' : 'Latest close'} · {dateText(row.as_of)}</span>
        {past && <button onClick={() => setDay(null)}>Back to latest</button>}
      </div>}
    </div>
    {!row ? <p role="status">{error ? 'Regime and risk unavailable. Retrying automatically.' :
      data?.message || 'Checking completed sessions…'}</p> : <>
      <div className="regime-grid">
        <Trend name={symbol} trend={row.regime} minMove={data.min_move} />
        <Trend name="Nifty 50" trend={row.market_regime} minMove={data.min_move} index />
        <Risk symbol={symbol} row={row} />
      </div>
      {rows.length > 1 && <Timeline symbol={symbol} rows={rows} selected={selected}
        onSelect={value => setDay(value === data.as_of ? null : value)} />}
      <details>
        <summary>How regimes and risk are determined <ChevronDown size={15} /></summary>
        <p>A bullish regime requires a gain of at least {data.min_move * 100}% over 20 sessions, with both the closing price
          and the 20-session average above the 50-session average. A bearish regime requires a loss of at least {data.min_move * 100}%
          with both below. Smaller moves count as sideways. Larger moves with conflicting signals count as mixed.</p>
        <p>Annualized volatility of 18%, 30% or 45% triggers moderate, elevated or high risk.
          A drawdown of 8% or 15% raises risk to at least elevated or high, respectively.
          These rules describe past conditions. The XGBoost forecast uses a separate calculation.</p>
        <small>{symbol} · {data.source} &nbsp; / &nbsp; Nifty 50 · {data.market_source} &nbsp; / &nbsp; Completed sessions in IST</small>
      </details>
    </>}
  </section>;
}
