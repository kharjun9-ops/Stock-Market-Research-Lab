import { useEffect, useState } from 'react';
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react';

export const money = new Intl.NumberFormat('en-IN', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
export const compact = new Intl.NumberFormat('en-IN', {
  notation: 'compact',
  maximumFractionDigits: 2,
});
export const format = (value, formatter = money) => Number.isFinite(value) ? formatter.format(value) : '—';
export const signed = (value, suffix = '') => Number.isFinite(value)
  ? `${value > 0 ? '+' : value < 0 ? '−' : ''}${money.format(Math.abs(value))}${suffix}`
  : '—';
export const tone = value => value > 0 ? 'positive' : value < 0 ? 'negative' : 'neutral';

const clock = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hour12: false,
});
const dateClock = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short',
  hour: '2-digit', minute: '2-digit', hour12: false,
});
export const timeLabel = timestamp => timestamp ? `${clock.format(timestamp * 1000)} IST` : '—';
export const dateLabel = timestamp => timestamp ? `${dateClock.format(timestamp * 1000)} IST` : '—';

export const feedLabels = {
  live: 'Market open', closed: 'Market closed', delayed: 'Feed delayed',
  snapshot: 'Latest snapshot', connecting: 'Connecting', unavailable: 'Feed unavailable',
};

export function FeedStatus({ market, compactLabel = false }) {
  const status = market?.status || 'connecting';
  const label = status === 'live' && compactLabel ? 'NSE LIVE' : feedLabels[status];
  return <span className={`feed-status ${status}`}><i />{label}</span>;
}

export function Change({ value, showIcon = false, suffix = '%' }) {
  const Icon = value > 0 ? ArrowUpRight : value < 0 ? ArrowDownRight : Minus;
  return <span className={`change ${tone(value)}`}>
    {showIcon && Number.isFinite(value) && <Icon size={14} />}
    {signed(value, suffix)}
  </span>;
}

export function Logo() {
  return <span className="brand">
    <span className="brand-mark" aria-hidden="true"><i /><i /></span>
    <span className="brand-text">RIFT<span>RESEARCH LAB</span></span>
  </span>;
}

export function Link({ to, onNavigate, rift = false, children, ...props }) {
  return <a href={to} {...props} onClick={event => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onNavigate(to, rift);
  }}>{children}</a>;
}

export async function api(path, signal) {
  const response = await fetch(path, { signal, cache: 'no-store' });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

export function useFeed(path, interval) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function refresh() {
      try {
        const value = await api(path, controller.signal);
        if (!controller.signal.aborted) {
          setData(value);
          setError(false);
        }
      } catch (cause) {
        if (cause.name !== 'AbortError') setError(true);
      }
      if (!controller.signal.aborted) timer = setTimeout(refresh, interval);
    }
    refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, interval]);
  return { data, error };
}
