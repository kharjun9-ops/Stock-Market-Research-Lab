import RegimePanel from './regime';
import { useEffect, useRef, useState } from 'react';
import {
  Activity, ArrowDown, ArrowDownUp, ArrowRight, ArrowUpRight, BarChart3, BookOpen, ChartNoAxesCombined,
  ChevronDown, ChevronLeft, ChevronRight, CircleHelp, Search, SlidersHorizontal, Star, X,
} from 'lucide-react';
import { api, Change, compact, dateLabel, FeedStatus, format, Link, timeLabel, tone, useFeed } from './shared';

const PERIODS = ['1D', '5D', '1M', '6M', '1Y'];
const PREFERRED = ['RELIANCE', 'HDFCBANK', 'INFY', 'TCS', 'ICICIBANK', 'SBIN', 'BHARTIARTL', 'ITC'];
const PER_PAGE = 10;

function useChart(symbol, period) {
  const key = symbol + period;
  const [resource, setResource] = useState(null);
  useEffect(() => {
    if (!symbol) return;
    const controller = new AbortController();
    let timer;
    async function refresh() {
      try {
        const data = await api(`/api/stocks/${encodeURIComponent(symbol)}/chart?style=candles&period=${period}`, controller.signal);
        if (!controller.signal.aborted) setResource(previous =>
          !data.candles?.length && previous?.key === key && previous.data?.candles?.length
            ? { key, data: { ...previous.data, cached: true } } : { key, data });
      } catch (error) {
        if (error.name !== 'AbortError') setResource(previous => previous?.key === key && previous.data ? previous : { key, error: true });
      }
      if (!controller.signal.aborted) timer = setTimeout(refresh, period === '1D' ? 45_000 : 120_000);
    }
    refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [symbol, period, key]);
  return resource?.key === key ? resource : null;
}

function Chart({ candles, period, reference, symbol, interval }) {
  const container = useRef(null);
  const [width, setWidth] = useState(620);
  const [hover, setHover] = useState(null);
  useEffect(() => {
    const observer = new ResizeObserver(entries => setWidth(Math.max(240, entries[0].contentRect.width)));
    observer.observe(container.current);
    return () => observer.disconnect();
  }, []);
  const height = 270;
  const pad = { left: 6, right: 70, top: 14, bottom: 25 };
  const plotWidth = width - pad.left - pad.right;
  const plotHeight = height - pad.top - pad.bottom;
  const step = plotWidth / candles.length;
  const body = Math.min(38, Math.max(1, step * .68));
  const x = index => pad.left + (index + .5) * step;
  const prices = candles.flatMap(([, , high, low]) => [high, low]);
  if (Number.isFinite(reference)) prices.push(reference);
  const minPrice = Math.min(...prices);
  const maxPrice = Math.max(...prices);
  const margin = Math.max(maxPrice - minPrice, maxPrice * .002) * .14 || 1;
  const low = minPrice - margin;
  const high = maxPrice + margin;
  const y = price => pad.top + (high - price) / (high - low) * plotHeight;
  const floor = height - pad.bottom;
  const multiDay = period === '5D' || period === '1M';
  // Space multi-day labels by session, including during a partial trading day.
  const sessions = [];
  if (multiDay) {
    candles.forEach(([stamp], i) => {
      const day = Math.floor((stamp + 19800) / 86400); // IST
      if (sessions.at(-1)?.day !== day) sessions.push({ day, start: i });
      sessions.at(-1).end = i;
    });
  }
  const count = multiDay ? sessions.length : candles.length;
  const ticks = Math.min(count, Math.max(2, Math.min(6, Math.floor(plotWidth / 54))));
  const labels = Array.from({ length: ticks }, (_, i) => {
    const index = Math.round((count - 1) * i / Math.max(1, ticks - 1));
    return multiDay ? Math.floor((sessions[index].start + sessions[index].end) / 2) : index;
  });
  const axisDate = new Intl.DateTimeFormat('en-IN', period === '1D' ?
    { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hour12: false } :
    { timeZone: 'Asia/Kolkata', month: 'short', day: 'numeric' });
  const sessionDate = new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric',
  });
  const selected = Math.min(hover ?? candles.length - 1, candles.length - 1);
  const active = candles[selected];
  const activeX = x(selected);

  function track(event) {
    const rect = event.currentTarget.getBoundingClientRect();
    const offset = (event.clientX - rect.left) * width / rect.width - pad.left;
    setHover(Math.max(0, Math.min(candles.length - 1, Math.floor(offset / step))));
  }
  function moveFocus(event) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End', 'Escape'].includes(event.key)) return;
    event.preventDefault();
    if (event.key === 'Escape') setHover(null);
    else if (event.key === 'Home') setHover(0);
    else if (event.key === 'End') setHover(candles.length - 1);
    else setHover(index => Math.max(0, Math.min(candles.length - 1, (index ?? candles.length - 1) + (event.key === 'ArrowRight' ? 1 : -1))));
  }

  return <div className="chart-wrap" ref={container}>
    <div className="candle-values" role="status">
      <span>{interval === 'Weekly' ? 'Week ending ' : ''}{sessionDate.format(active[0] * 1000)}
        {(period === '1D' || multiDay) && ' · ' + timeLabel(active[0])}</span>
      {['Open', 'High', 'Low', 'Close'].map((label, i) =>
        <span key={label}>{label} <strong>{format(active[i+1])}</strong></span>)}
    </div>
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" height={height}
      tabIndex={0} role="img" aria-label={`${symbol} ${period} candlestick chart. Use arrow keys to inspect prices.`}
      onPointerDown={track} onPointerMove={track} onPointerLeave={event => { if (event.pointerType === "mouse") setHover(null); }} onKeyDown={moveFocus} onBlur={() => setHover(null)}>
      {Array.from({ length: 5 }, (_, i) => {
        const value = high - i * (high - low) / 4;
        return <g key={i}>
          <line x1={pad.left} x2={width - pad.right} y1={y(value)} y2={y(value)} className="chart-grid" />
          <text x={width - pad.right + 9} y={y(value) + 4}>{format(value)}</text>
        </g>;
      })}
      {period === '5D' && sessions.slice(1).map(({ start }) =>
        <line key={start} x1={x(start - .5)} x2={x(start - .5)} y1={pad.top} y2={floor} className="chart-grid" />)}
      {labels.map((index, i) => {
        const date = axisDate.format(candles[index][0] * 1000);
        const labelX = multiDay ? Math.max(pad.left + 20, Math.min(width - pad.right - 20, x(index))) : x(index);
        const anchor = multiDay ? 'middle' : i === 0 ? 'start' : i === labels.length - 1 ? 'end' : 'middle';
        return <g key={index}>
          {period !== '5D' && <line x1={x(index)} x2={x(index)} y1={pad.top} y2={floor} className="chart-grid vertical" />}
          <text x={labelX} y={height - 6} textAnchor={anchor}>{date}</text>
        </g>;
      })}
      {Number.isFinite(reference) && <line x1={pad.left} x2={width - pad.right} y1={y(reference)} y2={y(reference)} className="chart-reference" />}
      {candles.map(([stamp, open, high, low, close], i) => {
        const color = close > open ? 'var(--positive)' : close < open ? 'var(--negative)' : 'var(--text)';
        const top = y(Math.max(open, close));
        const size = Math.abs(y(open) - y(close));
        return <g key={stamp} className="candle" stroke={color} fill={color}>
          <line x1={x(i)} x2={x(i)} y1={y(high)} y2={y(low)} strokeWidth={step > 6 ? 1.5 : 1} />
          <rect x={x(i) - body / 2} y={top} width={body} height={Math.max(1.2, size)} stroke="none" />
        </g>;
      })}
      {hover != null && <g>
        <line x1={activeX} x2={activeX} y1={pad.top} y2={floor} className="chart-crosshair" />
        <line x1={pad.left} x2={width - pad.right} y1={y(active[4])} y2={y(active[4])} className="chart-crosshair" />
      </g>}
    </svg>
  </div>;
}

function StockChart({ company, isSaved, toggleSave }) {
  const [period, setPeriod] = useState('1D');
  const resource = useChart(company.symbol, period);
  const data = resource?.data;
  const latest = data?.candles?.at(-1)?.[0];
  const tolerance = { '1D': 600, '5D': 2100, '1M': 7500 }[period];
  const delayed = Boolean(latest && tolerance && company.updated_at - latest > tolerance);
  const iconTitle = isSaved ? 'Remove from watchlist' : 'Add to watchlist';
  return <section className="panel stock-panel" aria-label="Selected stock chart">
    <div className="stock-panel-heading">
      <div className="stock-identity">
        <span className="stock-icon"><Activity size={20} /></span>
        <div><h2>{company.symbol}</h2><p>{company.name} <span>· NSE</span></p></div>
      </div>
      <button type="button" className={`icon-button star-button ${isSaved ? 'saved' : ''}`} aria-label={iconTitle}
        title={iconTitle} aria-pressed={isSaved} onClick={() => toggleSave(company.symbol)}><Star size={19} /></button>
    </div>
    <div className="stock-price-row">
      <div>
        <div className="stock-price">{Number.isFinite(company.price) ? `₹${format(company.price)}` : '—'}</div>
        <div className="stock-day"><Change value={company.percent} showIcon /><span>vs previous close</span></div>
      </div>
      <div className="segmented periods" role="group" aria-label="Chart period">
        {PERIODS.map(item => <button type="button" key={item} aria-pressed={period === item} onClick={() => setPeriod(item)}>{item}</button>)}
      </div>
    </div>
    {delayed && <p role="status" className="chart-delay">
      Chart delayed · Latest candle {dateLabel(latest)} · NSE quote {dateLabel(company.updated_at)}
    </p>}
    {data?.candles?.length ? <Chart key={company.symbol + period} candles={data.candles} period={period} interval={data.interval}
      reference={period === '1D' ? data.previous_close : null} symbol={company.symbol} /> :
      <div className="chart-empty"><ChartNoAxesCombined size={27} /><span>{resource ? 'Chart data unavailable' : 'Loading price history…'}</span></div>}
    <div className="chart-foot">
      <span className="positive">▲ Up</span><span className="negative">▼ Down</span>
      <span>{data?.interval} · INR</span>
      {period === '1D' && Number.isFinite(data?.previous_close) && <span><span className="legend-dash" /> Prev. close</span>}
      {data?.source && <span className="chart-source">{data.source}{data.cached ? ' · Cached' : ''}</span>}
    </div>
    <dl className="quote-details">
      {[['Open', company.open], ['Day high', company.high], ['Day low', company.low], ['Volume', company.volume]].map(([label, value]) =>
        <div key={label}><dt>{label}</dt><dd>{format(value, label === 'Volume' ? compact : undefined)}</dd></div>)}
    </dl>
  </section>;
}

function ExplainPanel({ company, navigate }) {
  const { data, error } = useFeed(`/api/stocks/${encodeURIComponent(company.symbol)}/analysis`, 40_000);
  const icons = [ChartNoAxesCombined, BarChart3];
  return <section className="panel explain-panel">
    <div className="panel-title"><span className="panel-icon"><Activity size={17} /></span><h2>Explain the move</h2></div>
    {data?.direction && <div className={`move-badge ${tone(data.quote.percent)}`}>
      <span />{data.direction === 'up' ? 'Trading higher' : data.direction === 'down' ? 'Trading lower' : 'Unchanged'}
    </div>}
    <p className="explain-summary">{data?.summary || (error ? 'Analysis is temporarily unavailable.' : 'Checking the latest market and sector data…')}</p>
    {data?.factors.length > 0 && <div className="factor-list">
      {data.factors.map((factor, i) => {
        const Icon = icons[i] || Activity;
        return <div className="factor" key={factor.name}>
          <Icon size={16} className="factor-icon" />
          <div><h3>{factor.name}</h3><p>{factor.detail}</p></div>
          <Change value={factor.value} suffix=" pp" />
        </div>;
      })}
    </div>}
    <div className="explain-news">
      <div className="related-heading">
        <h3><BookOpen size={15} /> Related coverage</h3>
        <Link to={`/news?${new URLSearchParams({ stock: company.symbol })}`} onNavigate={navigate}>See all <ArrowRight size={14} /></Link>
      </div>
      {data?.stories.length ? data.stories.slice(0, 2).map(story =>
        <Link key={story.id} to={`/news/${story.id}`} onNavigate={navigate} className="related-link">
          <span>{story.title}<small>{story.publisher}</small>
            {story.impact && <small className="potential-impact">{story.impact.reason}</small>}
          </span><ArrowUpRight size={15} />
        </Link>
      ) : <p>{data ? 'No matching headlines in the current feed.' : 'Checking recent headlines…'}</p>}
    </div>
    <div className="explain-note"><CircleHelp size={14} /><span>Comparisons and headlines give context. The cause of a price move can remain uncertain.</span></div>
  </section>;
}

function MarketOverview({ market }) {
  const indices = market?.indices?.slice(0, 3) || ['Nifty 50', 'Nifty Bank', 'Nifty IT'].map(name => ({ name }));
  const breadth = market?.breadth;
  return <section className="index-grid" aria-label="Market overview">
    {indices.map(index => <article key={index.name} className="panel index-card">
      <div className="index-wrap"><span>{index.name}</span><Activity size={16} /></div>
      <div className="index-numbers"><strong>{format(index.price)}</strong><Change value={index.percent} showIcon /></div>
    </article>)}
    <article className="panel index-card breadth-card">
      <div className="index-wrap"><span>Market breadth</span><BarChart3 size={16} /></div>
      <div className="breadth-values">
        <span><b className="positive">{breadth?.quoted ? breadth.up : '—'}</b> up</span>
        <span><b className="negative">{breadth?.quoted ? breadth.down : '—'}</b> down</span>
        <span><b>{breadth?.quoted ? breadth.flat : '—'}</b> flat</span>
      </div>
      {breadth?.quoted > 0 && <div className="breadth-bar" aria-hidden="true">
        <i style={{ flexGrow: breadth.up }} /><i style={{ flexGrow: breadth.down }} /><i style={{ flexGrow: breadth.flat }} />
      </div>}
    </article>
  </section>;
}

function StockTable({ companies, selected, onSelect, watchlist, toggleSave }) {
  const [filter, setFilter] = useState('');
  const [sector, setSector] = useState('');
  const [scope, setScope] = useState('all');
  const [sort, setSort] = useState({ field: 'default', descending: true });
  const [page, setPage] = useState(1);
  const sectors = [...new Set(companies.map(stock => stock.sector))].sort();
  const search = filter.trim().toLowerCase();
  const matches = companies.filter(stock =>
    (scope === 'all' || watchlist.includes(stock.symbol)) &&
    (!sector || stock.sector === sector) &&
    (!search || [stock.symbol, stock.name].some(term => term.toLowerCase().includes(search))));
  matches.sort((a, b) => {
    if (sort.field === 'default') {
      const rank = company => PREFERRED.includes(company.symbol) ? PREFERRED.indexOf(company.symbol) : PREFERRED.length;
      return rank(a) - rank(b) || a.symbol.localeCompare(b.symbol);
    }
    const av = a[sort.field];
    const bv = b[sort.field];
    if (av == null) return 1;
    if (bv == null) return -1;
    const order = typeof av === 'string' ? av.localeCompare(bv) : av - bv;
    return sort.descending ? -order : order;
  });
  const last = Math.max(1, Math.ceil(matches.length / PER_PAGE));
  const activePage = Math.min(last, page);
  const start = (activePage - 1) * PER_PAGE;
  const shown = matches.slice(start, start + PER_PAGE);

  function reorder(field) {
    setPage(1);
    setSort({ field, descending: sort.field === field ? !sort.descending : field !== 'symbol' });
  }
  const ariaSort = field => sort.field === field ? (sort.descending ? 'descending' : 'ascending') : 'none';

  return <section id="stock-universe" tabIndex={-1} className="panel universe">
    <div className="universe-heading">
      <div><h2>Stock universe</h2><p>All {companies.length || 50} Nifty 50 companies</p></div>
      <div className="segmented" role="group" aria-label="Stock list">
        <button type="button" aria-pressed={scope === 'all'} onClick={() => { setScope('all'); setPage(1); }}>All stocks</button>
        <button type="button" aria-pressed={scope === 'watchlist'} onClick={() => { setScope('watchlist'); setPage(1); }}><Star size={14} /> Watchlist</button>
      </div>
    </div>
    <div className="stock-filters">
      <label className="searchbox"><Search size={17} /><input value={filter} placeholder="Search company or symbol" aria-label="Search company or symbol"
        onChange={event => { setFilter(event.target.value); setPage(1); }} />
        {filter && <button className="clear-search" type="button" aria-label="Clear search" onClick={() => { setFilter(''); setPage(1); }}><X size={15} /></button>}
      </label>
      <label className="selectbox"><SlidersHorizontal size={16} />
        <select aria-label="Filter by sector" value={sector} onChange={event => { setSector(event.target.value); setPage(1); }}>
          <option value="">All sectors</option>
          {sectors.map(item => <option key={item}>{item}</option>)}
        </select><ChevronDown size={15} />
      </label>
    </div>
    <div className="table-scroller">
      <table>
        <thead><tr>
          <th scope="col"><span className="sr-only">Watchlist</span></th>
          <th scope="col" aria-sort={ariaSort('symbol')}><button onClick={() => reorder('symbol')}>Company <ArrowDownUp size={13} /></button></th>
          <th scope="col">Sector</th>
          <th scope="col" aria-sort={ariaSort('price')} className="number-cell"><button onClick={() => reorder('price')}>Price <ArrowDownUp size={13} /></button></th>
          <th scope="col" aria-sort={ariaSort('percent')} className="number-cell"><button onClick={() => reorder('percent')}>Change <ArrowDownUp size={13} /></button></th>
          <th scope="col" className="number-cell">Volume</th>
          <th scope="col"><span className="sr-only">Research</span></th>
        </tr></thead>
        <tbody>
          {shown.map(company => {
            const saved = watchlist.includes(company.symbol);
            return <tr key={company.symbol} className={company.symbol === selected ? 'selected-row' : ''}
              onClick={() => onSelect(company.symbol)}>
              <td><button className={`star-button table-star ${saved ? 'saved' : ''}`} type="button"
                aria-label={`${saved ? 'Remove' : 'Save'} ${company.symbol} ${saved ? 'from' : 'to'} watchlist`}
                aria-pressed={saved} onClick={event => { event.stopPropagation(); toggleSave(company.symbol); }}><Star size={16} /></button></td>
              <td><button type="button" className="table-company" onClick={event => { event.stopPropagation(); onSelect(company.symbol); }} aria-label={`Research ${company.symbol}`}>
                <b>{company.symbol}</b><span>{company.name}</span>
              </button></td>
              <td><span className="sector-cell">{company.sector}</span></td>
              <td className="number-cell">{Number.isFinite(company.price) ? `₹${format(company.price)}` : '—'}</td>
              <td className="number-cell"><Change value={company.percent} /></td>
              <td className="number-cell">{format(company.volume, compact)}</td>
              <td><ChevronRight size={16} className="row-chevron" /></td>
            </tr>;
          })}
          {!shown.length && <tr><td colSpan="7" className="table-empty">
            {!companies.length ? 'Loading the Nifty 50 company list…' : scope === 'watchlist' && !watchlist.length ?
              'Your watchlist is empty. Select a star next to a company to save it.' : 'No stocks match your filters.'}
          </td></tr>}
        </tbody>
      </table>
    </div>
    <div className="table-footer">
      <span>{matches.length ? `${start + 1}–${start + shown.length} of ${matches.length} companies` : '0 companies'}</span>
      <div>
        <button className="icon-button" type="button" aria-label="Previous stock page" disabled={activePage <= 1} onClick={() => setPage(activePage - 1)}><ChevronLeft size={16} /></button>
        <span>{activePage} / {last}</span>
        <button className="icon-button" type="button" aria-label="Next stock page" disabled={activePage >= last} onClick={() => setPage(activePage + 1)}><ChevronRight size={16} /></button>
      </div>
    </div>
  </section>;
}

export default function MarketPage({ market, navigate, stock, selectStock }) {
  const companies = market?.stocks || [];
  const selected = companies.find(company => company.symbol === stock) || companies.find(company => company.symbol === 'RELIANCE') || companies[0];
  const [watchlist, setWatchlist] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem('rift-watchlist') || '[]');
      return Array.isArray(saved) ? saved : [];
    } catch { return []; }
  });
  const chart = useRef(null);

  function toggleSave(symbol) {
    const next = watchlist.includes(symbol) ? watchlist.filter(item => item !== symbol) : [...watchlist, symbol];
    setWatchlist(next);
    try { localStorage.setItem('rift-watchlist', JSON.stringify(next)); } catch { /* The in-memory list is still available. */ }
  }
  function onSelect(symbol) {
    selectStock(symbol);
    chart.current?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth', block: 'start' });
    chart.current?.focus({ preventScroll: true });
  }
  const stockNews = selected && `/news?${new URLSearchParams({ stock: selected.symbol })}`;
  return <main id="main-content" tabIndex={-1} className="shell inner-page market-page">
    <div className="page-heading" data-enter>
      <div>
        <div className="section-kicker"><span /> NSE INDIA</div>
        <h1>Market Lab</h1>
        <p>Track the Nifty 50 and see the evidence behind each move.</p>
      </div>
      <div className="heading-market-status">
        <FeedStatus market={market} />
        {market?.updated_at && <span>As of {dateLabel(market.updated_at)}</span>}
      </div>
    </div>
    <MarketOverview market={market} />
    <div className="research-toolbar" ref={chart} tabIndex={-1}>
      {selected && <div className="research-picker">
        <label htmlFor="research-company">Research a company</label>
        <div className="selectbox">
          <select id="research-company" value={selected.symbol} onChange={event => selectStock(event.target.value)}>
            {companies.map(company => <option key={company.symbol} value={company.symbol}>{company.symbol} · {company.name}</option>)}
          </select><ChevronDown size={15} />
        </div>
      </div>}
      <a href="#stock-universe" className="jump-link">Browse stocks <ArrowDown size={15} /></a>
    </div>
    <div className="research-grid">
      {selected ? <>
        <StockChart company={selected} isSaved={watchlist.includes(selected.symbol)} toggleSave={toggleSave} />
        <ExplainPanel company={selected} key={selected.symbol} navigate={navigate} />
      </> : <div className="panel market-placeholder"><Activity size={26} />
        {market?.status === 'unavailable' ? 'Market data is temporarily unavailable.' : 'Connecting to the NSE market feed…'}
      </div>}
    </div>
    {selected && <RegimePanel key={`regime-${selected.symbol}`} symbol={selected.symbol} />}
    {selected && <Forecast key={selected.symbol} symbol={selected.symbol} />}
    <StockTable companies={companies} selected={selected?.symbol} onSelect={onSelect} watchlist={watchlist} toggleSave={toggleSave} />
    <div className="market-footnote"><span>NSE quotes refresh about every 40 seconds during this session. All timestamps use IST.</span>
      <Link to={stockNews || '/news'} onNavigate={navigate}>{selected ? `News for ${selected.symbol}` : 'Read market news'} <ArrowRight size={15} /></Link>
    </div>
  </main>;
}

const percent = value => (100 * value).toFixed(1) + '%';

function ForecastDrivers({ factors }) {
  if (!factors.length) return <small>No input moved this score away from the model baseline.</small>;
  const driver = f => <div className="forecast-driver" key={f.name}>
    <p>{f.name} {f.value == null ? '· Missing' : f.name === '14-day RSI' ? (f.value * 100).toFixed(1) : percent(f.value)}
      <strong className={tone(f.effect)}>{f.effect > 0 ? '↑ Higher' : '↓ Lower'}</strong></p>
    <div className="driver-track"><div style={{
      width: percent(Math.abs(f.effect / factors[0].effect)),
      background: f.effect > 0 ? 'var(--positive)' : 'var(--negative)',
    }} /></div>
  </div>;
  return <div>
    <small>What influenced the score</small>
    {factors.slice(0, 3).map(driver)}
    {factors.length > 3 && <details><summary>Show {factors.length - 3} more factors</summary>
      {factors.slice(3).map(driver)}</details>}
    <small>Bar lengths compare the size of each SHAP contribution. Arrows show how it shifted the score.</small>
  </div>;
}

function Forecast({ symbol }) {
  const { data, error } = useFeed(`/api/stocks/${encodeURIComponent(symbol)}/forecast`, 120_000);
  return <section className="panel forecast">
    <div className="panel-title"><span className="panel-icon"><ChartNoAxesCombined size={17} /></span>
      <h2>Next session · {symbol}</h2></div>
    {error || !data || data.message ? <p>{error ? 'Forecast unavailable. Retrying automatically.' :
      data?.message || 'Training XGBoost on completed sessions…'}</p> :
      <div className="forecast-body">
        <div>
          <small>XGBoost v3 · Close after {data.as_of}</small>
          <h3>{Math.abs(data.up - .5) < .05 ? 'No clear direction' : data.up > .5 ? 'Leans higher' : 'Leans lower or flat'}</h3>
          <div className="score-track"><div style={{ width: percent(data.up) }} /></div>
          <p>Higher {percent(data.up)} · Lower or flat {percent(1 - data.up)}</p>
          <small>Relative to ₹{format(data.close)} · {data.source}</small>
          <p>{data.samples.toLocaleString('en-IN')} training examples since {data.history_start}</p>
          <small>Scores from 45% to 55% indicate a weak signal.
            {data.samples < 400 && ' Limited history is available for this forecast.'}</small>
        </div>
        <ForecastDrivers factors={data.factors} />
      </div>}
  </section>;
}
