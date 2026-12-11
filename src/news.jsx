import { useState } from 'react';
import {
  ArrowLeft, ArrowRight, ArrowUpRight, ChevronDown, CircleHelp, ExternalLink,
  Newspaper, Search, SlidersHorizontal, X,
} from 'lucide-react';
import { Change, dateLabel, format, Link } from './shared';

const viewStock = symbol => `/market?${new URLSearchParams({ stock: symbol })}`;
const tone = direction => direction.toLowerCase();

function ImpactPill({ impact }) {
  const direction = impact.direction === 'Upside' || impact.direction === 'Downside' ? `Possible ${tone(impact.direction)}` : impact.direction;
  return <span className={`impact-pill ${tone(impact.direction)}`}><span />{direction}</span>;
}

function StoryImage({ article, className = '', eager = false }) {
  const [failed, setFailed] = useState(false);
  return <div className={`story-image ${className}`}>
    {!failed && article.image
      ? <img src={`/api/news-image/${article.id}`} alt="" loading={eager ? "eager" : "lazy"} onError={() => setFailed(true)} />
      : <Newspaper size={34} aria-hidden="true" />}
  </div>;
}

function StoryMeta({ article }) {
  return <div className="story-meta"><span>{article.publisher}</span><i />{dateLabel(article.published_at)}</div>;
}

function Tags({ impacts }) {
  return <div className="story-tags" aria-label="Stocks covered">
    {impacts.slice(0, 4).map(item => <span key={item.symbol}>{item.symbol}</span>)}
    {impacts.length > 4 && <span>+{impacts.length - 4}</span>}
  </div>;
}

export function NewsPage({ feed, error, market, navigate, symbol, setSymbol }) {
  const [query, setQuery] = useState('');
  const [source, setSource] = useState('');
  const [limit, setLimit] = useState(12);
  const articles = feed?.articles || [];
  const sources = [...new Set(articles.map(article => article.publisher))].sort();
  const symbols = [...new Set(articles.flatMap(article => article.impacts.map(impact => impact.symbol)).concat(symbol ? [symbol] : []))].sort();
  const search = query.trim().toLowerCase();
  const filtered = articles.filter(article =>
    (!search || [article.title, article.summary, ...article.impacts.map(impact => impact.symbol)].some(value => value.toLowerCase().includes(search))) &&
    (!symbol || article.impacts.some(impact => impact.symbol === symbol)) &&
    (!source || article.publisher === source));
  const filteredView = Boolean(search || symbol || source);
  const storyLink = id => `/news/${id}${symbol ? `?${new URLSearchParams({ stock: symbol })}` : ''}`;
  function clearFilters() {
    setQuery('');
    setSymbol('');
    setSource('');
    setLimit(12);
  }
  const featured = filtered[0];
  const rest = filtered.slice(1, limit);
  const status = error || feed?.status === 'unavailable' ? 'unavailable' : feed?.status || 'connecting';
  const companies = new Map(market?.stocks?.map(item => [item.symbol, item.name]) || []);

  return <main id="main-content" tabIndex={-1} className="shell inner-page news-page">
    <div className="page-heading" data-enter>
      <div>
        <div className="section-kicker"><span /> INDIAN MARKET NEWS</div>
        <h1>News Intel</h1>
        <p>Read the headlines and see how they may affect the stocks you follow.</p>
      </div>
      <div className="heading-market-status">
        <span className={`feed-status ${status === 'connected' ? 'live' : status}`}><i />
          {status === 'connected' ? 'News feed active' : status === 'cached' ? 'Cached headlines' :
            status === 'unavailable' ? 'Feed unavailable' : 'Connecting'}
        </span>
        {feed?.updated_at && <span>Checked {dateLabel(feed.updated_at)}</span>}
      </div>
    </div>
    <div className="news-toolbar" aria-label="Headline filters">
      <label className="searchbox"><Search size={18} /><input value={query} placeholder="Search headlines or stocks" aria-label="Search headlines or stocks"
        onChange={event => { setQuery(event.target.value); setLimit(12); }} />
        {query && <button className="clear-search" type="button" aria-label="Clear headline search" onClick={() => { setQuery(''); setLimit(12); }}><X size={15} /></button>}
      </label>
      <label className="selectbox"><SlidersHorizontal size={16} />
        <select aria-label="Filter news by stock" value={symbol} onChange={event => { setSymbol(event.target.value); setLimit(12); }}>
          <option value="">All stocks</option>
          {symbols.map(item => <option key={item} value={item}>{item}{companies.has(item) ? ` · ${companies.get(item)}` : ''}</option>)}
        </select><ChevronDown size={14} />
      </label>
      <label className="selectbox">
        <select aria-label="Filter news by publisher" value={source} onChange={event => { setSource(event.target.value); setLimit(12); }}>
          <option value="">All sources</option>
          {sources.map(item => <option key={item}>{item}</option>)}
        </select><ChevronDown size={14} />
      </label>
    </div>
    {filteredView && <div className="filter-summary">
      <span role="status">{filtered.length} {filtered.length === 1 ? 'story' : 'stories'}{symbol ? ` for ${symbol}` : ''}</span>
      <button type="button" className="filter-reset" onClick={clearFilters}><X size={15} /> Clear filters</button>
    </div>}
    {featured ? <>
      <Link to={storyLink(featured.id)} onNavigate={navigate} className="panel feature-story">
        <StoryImage article={featured} key={featured.id} eager />
        <div className="feature-story-body">
          <StoryMeta article={featured} />
          <h2>{featured.title}</h2>
          {featured.summary && <p>{featured.summary}</p>}
          <Tags impacts={featured.impacts} />
          <span className="read-story">Read story <ArrowUpRight size={17} /></span>
        </div>
      </Link>
      {rest.length > 0 && <>
        <div className="news-list-heading"><h2>Latest coverage</h2><span>{filtered.length} stories</span></div>
        <div className="news-grid">
          {rest.map(article => <article key={article.id} className="panel news-card">
            <Link to={storyLink(article.id)} onNavigate={navigate}>
              <StoryImage article={article} />
              <div className="news-card-body">
                <StoryMeta article={article} />
                <h3>{article.title}</h3>
                <div className="news-card-foot"><Tags impacts={article.impacts} /><ArrowUpRight size={16} /></div>
              </div>
            </Link>
          </article>)}
        </div>
      </>}
      {filtered.length > limit && <button className="button secondary load-more" type="button" onClick={() => setLimit(limit + 12)}>Load more stories <ChevronDown size={16} /></button>}
    </> : <div className="panel news-empty"><Newspaper size={26} /><p>{
      status === 'connecting' ? 'Loading market headlines…' : status === 'unavailable' ?
        'The news feed is temporarily unavailable.' : 'No stories match your filters.'
    }</p></div>}
  </main>;
}

export function NewsReader({ id, feed, error, market, navigate, stock }) {
  const article = feed?.articles.find(item => item.id === id);
  const loading = !error && (!feed || feed.status === 'connecting');
  return <main id="main-content" tabIndex={-1} className="shell inner-page reader-page">
    <Link to={stock ? `/news?${new URLSearchParams({ stock })}` : '/news'} onNavigate={navigate} className="back-link"><ArrowLeft size={16} /> Back to News Intel</Link>
    {!article ? <div className="panel news-empty"><Newspaper size={26} /><p>{loading ? 'Loading story…' : 'This story is unavailable in the current news feed.'}</p></div> :
      <div className="reader-grid" data-enter>
        <article className="reader-article">
          <StoryMeta article={article} />
          <h1>{article.title}</h1>
          <Tags impacts={article.impacts} />
          <a href="#stock-impact" className="jump-link reader-jump">See stock impact <ArrowRight size={15} /></a>
          <StoryImage article={article} key={article.id} className="reader-image" eager />
          <div className="reader-body">
            <h2>From {article.publisher}</h2>
            <p>{article.summary || 'Open the publisher’s article to read the story.'}</p>
            <a className="button secondary" href={article.url} target="_blank" rel="noopener noreferrer">Read full article <ExternalLink size={16} /></a>
          </div>
        </article>
        <aside id="stock-impact" tabIndex={-1} className="panel impact-panel" aria-labelledby="impact-heading">
          <div className="panel-title"><span className="panel-icon"><Newspaper size={17} /></span><h2 id="impact-heading">Stock impact</h2></div>
          <p>How this story may affect the companies it mentions.</p>
          <div className="impact-list">
            {article.impacts.map(impact => {
              const quote = market?.stocks?.find(item => item.symbol === impact.symbol) ||
                market?.indices?.find(item => item.symbol === impact.symbol);
              return <div className="impact-card" key={impact.symbol}>
                <div className="impact-head"><div><h3>{impact.symbol}</h3><span>{impact.name}</span></div><ImpactPill impact={impact} /></div>
                <div className="impact-event">{impact.type}</div>
                <p>{impact.reason}</p>
                {Number.isFinite(quote?.price) && <div className="impact-quote">
                  <span>Session move</span><span>{impact.symbol === 'NIFTY 50' ? '' : '₹'}{format(quote.price)} <Change value={quote.percent} /></span>
                  {quote.updated_at && <small>{dateLabel(quote.updated_at)} · NSE</small>}
                </div>}
                <Link to={impact.symbol === 'NIFTY 50' ? '/market' : viewStock(impact.symbol)} onNavigate={navigate} className="impact-link">
                  {impact.symbol === 'NIFTY 50' ? 'View market' : 'Research stock'} <ArrowRight size={15} />
                </Link>
              </div>;
            })}
          </div>
          <div className="explain-note"><CircleHelp size={15} /><span>Impact labels are inferred from the publisher’s headline and excerpt. Session moves reflect NSE quotes.</span></div>
        </aside>
      </div>}
  </main>;
}
