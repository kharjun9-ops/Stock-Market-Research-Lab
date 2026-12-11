import { useCallback, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Activity, Menu, Newspaper, X } from 'lucide-react';
import { FeedStatus, Link, Logo, useFeed } from './shared';
import Landing from './landing';
import PixelRift from './pixel-rift';
import MarketPage from './market';
import { NewsPage, NewsReader } from './news';
import './fonts.css';
import './styles.css';

const locationPath = () => window.location.pathname + window.location.search;
const navigation = [
  { label: 'Overview', path: '/' },
  { label: 'Market Lab', path: '/market', icon: Activity },
  { label: 'News Intel', path: '/news', icon: Newspaper },
];

function Header({ path, navigate, market }) {
  const [menu, setMenu] = useState(false);
  const overview = path === '/';
  const toggle = useRef(null);
  function handleKey(event) {
    if (menu && event.key === 'Escape') {
      setMenu(false);
      toggle.current?.focus();
    }
  }
  function go(to, transition) {
    setMenu(false);
    navigate(to, transition);
  }
  return <header className={overview ? "topbar overview-topbar" : "topbar"} onKeyDown={handleKey}>
    <div className="shell topbar-inner">
      <Link to="/" onNavigate={go} aria-label="RIFT home" className="brand-link"><Logo /></Link>
      {overview ? <a href="#inside" className="overview-header-link">About RIFT</a> : <>
        <button type="button" ref={toggle} className="mobile-toggle icon-button" aria-label={menu ? 'Close navigation' : 'Open navigation'}
          aria-expanded={menu} aria-controls="primary-nav" onClick={() => setMenu(!menu)}>
          {menu ? <X size={21} /> : <Menu size={21} />}
        </button>
        <nav className={menu ? 'main-nav open' : 'main-nav'} id="primary-nav" aria-label="Main navigation">
          {navigation.map(({ path: target, label, icon: Icon }) => <Link key={target} to={target} onNavigate={go}
            aria-current={path.startsWith(target) && target !== '/' ? 'page' : undefined}>{Icon && <Icon size={15} aria-hidden="true" />}{label}</Link>)}
        </nav>
        <div className="topbar-right"><FeedStatus market={market} compactLabel /></div>
      </>}
    </div>
  </header>;
}

function Footer({ navigate }) {
  return <footer className="footer shell">
    <Link to="/" onNavigate={navigate} aria-label="RIFT home"><Logo /></Link>
    <span>Market data from NSE. Headlines from Mint and The Economic Times.</span>
  </footer>;
}

function App() {
  const [route, setRoute] = useState(locationPath);
  const [destination, setDestination] = useState(null);
  const { data: market, error: marketError } = useFeed('/api/market', 40_000);
  const { data: news, error: newsError } = useFeed('/api/news', 90_000);
  const [path, query = ''] = route.split('?');
  const marketInfo = marketError && !market ? { status: 'unavailable' } : marketError && market?.status === 'live' ? { ...market, status: 'delayed' } : market;

  useEffect(() => {
    const pop = () => {
      setDestination(null);
      setRoute(locationPath());
    };
    window.addEventListener('popstate', pop);
    return () => window.removeEventListener('popstate', pop);
  }, []);
  useEffect(() => {
    document.title = (path === '/market' ? 'Market Lab · ' : path.startsWith('/news') ? 'News Intel · ' : '') + 'RIFT Research Lab';
  }, [path]);

  useEffect(() => {
    if (path !== '/') return;
    const content = document.getElementById('main-content');
    const loaderUrl = '/assets/moments/moments.js';
    let dispose;
    let cancelled = false;
    window.__momentsManual = true;
    import(/* @vite-ignore */ loaderUrl).then(async effects => {
      if (cancelled) return;
      await effects.mountAll(content);
      dispose = () => effects.unmountAll(content);
      if (cancelled) dispose();
    }).catch(() => { /* The heading remains readable without the optional effect. */ });
    return () => { cancelled = true; dispose?.(); };
  }, [path]);

  const commitRoute = useCallback(to => {
    window.history.pushState({}, '', to);
    setRoute(to);
    window.scrollTo({ top: 0, behavior: 'instant' });
    requestAnimationFrame(() => document.getElementById('main-content')?.focus({ preventScroll: true }));
  }, []);
  const finishTransition = useCallback(() => setDestination(null), []);

  function navigate(to, rift = false) {
    if (destination || route === to) return;
    if (rift && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setDestination(to);
    } else {
      commitRoute(to);
    }
  }

  function selectStock(symbol) {
    const to = `/market?${new URLSearchParams({ stock: symbol })}`;
    window.history.replaceState({}, '', to);
    setRoute(to);
  }
  function filterNews(symbol) {
    const to = symbol ? `/news?${new URLSearchParams({ stock: symbol })}` : '/news';
    window.history.replaceState({}, '', to);
    setRoute(to);
  }

  const stock = new URLSearchParams(query).get('stock');
  let page;
  if (path === '/market') {
    page = <MarketPage market={marketInfo} navigate={navigate} stock={stock} selectStock={selectStock} />;
  } else if (path === '/news') {
    page = <NewsPage symbol={stock || ''} setSymbol={filterNews} feed={news} error={newsError} market={marketInfo} navigate={navigate} />;
  } else if (path.startsWith('/news/')) {
    page = <NewsReader id={path.slice(6)} stock={stock} feed={news} error={newsError} market={marketInfo} navigate={navigate} />;
  } else {
    page = <Landing navigate={navigate} />;
  }
  return <>
    <a href="#main-content" className="skip-link">Skip to content</a>
    <Header key={path === '/' ? 'overview' : 'workspace'} path={path} navigate={navigate} market={marketInfo} />
    {page}
    <Footer navigate={navigate} />
    {destination && <PixelRift destination={destination} onCover={commitRoute} onFinish={finishTransition} />}
  </>;
}

createRoot(document.getElementById('root')).render(<App />);
