import { useNavigate } from 'react-router-dom';
import Logo from '../components/Logo';
import SEO from '../components/SEO';
import {
  IconLayers,
  IconCode,
  IconSparkles,
  IconLock,
} from '../components/Icons';

const FEATURE_CARDS = [
  {
    icon: IconSparkles,
    tag: 'Hybrid RAG',
    title: 'RAG Chat Engine',
    desc: 'Query your repository using Hybrid RAG (Retrieval-Augmented Generation). Combines semantic vector chunks and file-structure graphs to generate accurate, context-grounded answers.',
  },
  {
    icon: IconLayers,
    tag: 'AST + NetworkX',
    title: 'Graph Explorer',
    desc: 'Map code relationships visually. The graph builder analyzes module imports, class/function invocations, and computes file coupling metrics via NetworkX algorithms.',
  },
  {
    icon: IconLock,
    tag: 'OSV + Bandit',
    title: 'Vulnerability Scanner',
    desc: 'Automatically scan for hardcoded secrets, check dependencies against the OSV database, and run static analysis (Bandit) to surface structural flaws.',
  },
];

const TIMELINE = [
  {
    title: '1. Clone & Preprocess',
    desc: 'Clones private/public repositories using secure OAuth or classic token authorization, filters out lockfiles/assets, and parses code files safely.',
  },
  {
    title: '2. Relationship Extraction',
    desc: 'Builds a code relationship graph mapping module import connections, class dependencies, and function reference couplings.',
  },
  {
    title: '3. Vector Memory Indexing',
    desc: 'Indexes file chunks in local ChromaDB collections to serve rapid semantic retrieval during user questions.',
  },
  {
    title: '4. LLM Summary & Verification',
    desc: 'Consults Google Gemini using structured prompt architectures to summarize motive, patterns, and security alerts, delivering a unified codebase dashboard.',
  },
];

const TECH_GROUPS = [
  {
    label: 'Frontend',
    items: ['React 19', 'Vite', 'React Router', 'Custom SVG Graph'],
  },
  {
    label: 'Backend & Parsing',
    items: ['FastAPI', 'Tree-sitter', 'NetworkX', 'Bandit'],
  },
  {
    label: 'AI, Memory & Auth',
    items: ['Google Gemini', 'ChromaDB', 'Firebase Auth', 'Firestore'],
  },
];

export default function About() {
  const navigate = useNavigate();

  return (
    <>
      <SEO 
        title="About"
        description="Learn about RepoMind's AI-powered codebase intelligence system providing structured breakdowns, dependency mapping, security scanning, and context-aware chat."
        path="/about"
      />
      <div className="dashboard">
      <nav className="dashboard-nav">
        <div style={{ cursor: 'pointer' }} onClick={() => navigate('/dashboard')}>
          <Logo size="sm" />
        </div>
        <div className="dashboard-user">
          <button className="nav-pill" onClick={() => navigate('/dashboard')}>
            Dashboard
          </button>
          <button className="nav-pill" onClick={() => navigate('/history')}>
            History
          </button>
          <button className="nav-pill active" onClick={() => navigate('/about')}>
            About
          </button>
        </div>
      </nav>

      <div className="dashboard-content">
        <div className="dashboard-main about-page">
          <div className="about-hero">
            <div className="about-badge">AI Codebase Intelligence</div>
            <h1>About <em>RepoMind</em></h1>
            <p>
              A next-generation codebase intelligence system providing structured breakdowns, interactive dependency graphs, security scanning, and context-aware chat.
            </p>
            <div className="about-hero-actions">
              <button className="btn btn-primary" onClick={() => navigate('/dashboard')}>
                Analyze a Repository
              </button>
              <button className="btn btn-secondary" onClick={() => navigate('/history')}>
                View History
              </button>
            </div>
          </div>

          <div className="about-feature-grid">
            {FEATURE_CARDS.map(({ icon: Icon, tag, title, desc }) => (
              <div
                key={title}
                className="summary-section about-feature-card"
              >
                <div className="about-feature-top">
                  <div className="about-feature-icon"><Icon /></div>
                  <span className="about-feature-tag">{tag}</span>
                </div>
                <h2>{title}</h2>
                <p className="summary-text" style={{ fontSize: '0.9rem', margin: 0 }}>{desc}</p>
              </div>
            ))}
          </div>

          <div className="summary-section about-how-it-works">
            <h2><IconCode /> How it Works</h2>
            <div className="about-timeline">
              {TIMELINE.map((step) => (
                <div className="about-timeline-item" key={step.title}>
                  <div className="about-timeline-dot" />
                  <h3>{step.title}</h3>
                  <p className="summary-text" style={{ fontSize: '0.9rem', margin: 0 }}>{step.desc}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="summary-section about-stack">
            <h2><IconLayers /> The Tech Stack</h2>
            <div className="about-stack-grid">
              {TECH_GROUPS.map((group) => (
                <div className="about-stack-group" key={group.label}>
                  <h3>{group.label}</h3>
                  <div className="about-stack-tags">
                    {group.items.map((tech) => (
                      <span key={tech} className="tech-tag">{tech}</span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
    </>
  );
}
