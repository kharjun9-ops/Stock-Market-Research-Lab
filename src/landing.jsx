import { Activity, ArrowDown, ArrowUpRight, BarChart3, Layers3, Newspaper } from 'lucide-react';
import { Link } from './shared';

const researchSteps = [
  { icon: Activity, title: 'Start with the price', description: 'Compare the latest quote with the previous close. Check the intraday range and trading volume for context.' },
  { icon: Layers3, title: 'Compare with peers', description: 'See whether a move is common across the Nifty 50 or stands out against other tracked companies in its sector.' },
  { icon: Newspaper, title: 'Check the headlines', description: 'Find relevant earnings, orders or regulatory news and see how those events could affect the companies mentioned.' },
];

function EnterLab({ navigate }) {
  return <Link to="/market" onNavigate={navigate} rift className="button primary">
    Enter the Lab <ArrowUpRight size={20} />
  </Link>;
}

export default function Landing({ navigate }) {
  return <main id="main-content" tabIndex={-1} className="landing">
    <div className="overview-progress" aria-hidden="true" />
    <section className="hero" aria-labelledby="hero-heading" data-enter>
      <div className="hero-art" aria-hidden="true" />
      <div className="hero-shade" aria-hidden="true" />
      <div className="shell hero-inner">
        <div className="hero-content">
          <div className="hero-eyebrow"><span /> NSE research lab</div>
          <h1 id="hero-heading" data-moment="liquid-type" data-moment-opts='{"strength":0.34}'>Indian stock<br /><span>analysis.</span></h1>
          <p className="hero-description">Follow all 50 Nifty 50 stocks. Compare price moves with the market and see which headlines could affect each company.</p>
          <div className="hero-actions"><EnterLab navigate={navigate} /></div>
          <div className="overview-scope"><span>National Stock Exchange</span><span>Quotes in INR</span></div>
        </div>
        <a href="#inside" className="scroll-link"><ArrowDown size={15} /> <span>Inside RIFT</span></a>
      </div>
    </section>
    <section id="inside" tabIndex={-1} className="shell inside overview-method" aria-labelledby="inside-heading">
      <div className="inside-intro overview-reveal">
        <div className="section-kicker"><span /> Research approach</div>
        <h2 id="inside-heading">What moves<br />a <span>stock?</span></h2>
        <p>RIFT brings price, peers and news together so you can judge the evidence behind a move.</p>
      </div>
      <ol className="method-steps">
        {researchSteps.map(({ icon: Icon, title, description }) => <li className="method-step" key={title}>
          <span className="method-icon"><Icon size={21} /></span>
          <div><h3>{title}</h3><p>{description}</p></div>
        </li>)}
      </ol>
    </section>
    <section className="coverage-band" aria-labelledby="coverage-heading">
      <div className="shell overview-coverage">
        <div className="inside-intro overview-reveal">
          <div className="section-kicker"><span /> Data sources</div>
          <h2 id="coverage-heading">The data<br /><span>behind RIFT.</span></h2>
          <p>Quotes carry exchange timestamps in Indian Standard Time. Related headlines and peer comparisons give context when the cause of a move is unclear.</p>
        </div>
        <div className="coverage-details">
          <div className="coverage-lead"><BarChart3 size={18} /><h3>Nifty 50 coverage</h3></div>
          <dl>
            <div><dt>Company universe</dt><dd>50 NSE-listed stocks</dd></div>
            <div><dt>Quote refresh</dt><dd>About every 40 seconds</dd></div>
            <div><dt>News sources</dt><dd>Mint and The Economic Times</dd></div>
          </dl>
          <EnterLab navigate={navigate} />
        </div>
      </div>
    </section>
  </main>;
}
