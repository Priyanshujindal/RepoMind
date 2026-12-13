import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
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
    title: 'RAG Chat Engine',
    desc: 'Query your repository using Hybrid RAG (Retrieval-Augmented Generation). Combines semantic vector chunks and file-structure graphs to generate accurate, context-grounded answers.',
  },
  {
    icon: IconLayers,
    title: 'Graph Explorer',
    desc: 'Map code relationships visually. The graph builder analyzes module imports, class/function invocations, and computes file coupling metrics via NetworkX algorithms.',
  },
  {
    icon: IconLock,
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

const TECH_STACK = ['React', 'Vite', 'FastAPI', 'Firestore', 'ChromaDB', 'NetworkX', 'Google Gemini'];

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
        <Logo size="sm" />
        <div className="nav-links" style={{ display: 'flex', gap: 'var(--space-md)', alignItems: 'center' }}>
          <button className="btn btn-secondary btn-sm" onClick={() => navigate('/dashboard')}>
            Back to Dashboard
          </button>
        </div>
      </nav>

      <div className="dashboard-content">
        <div className="dashboard-main about-page">
          <motion.div
            className="about-hero"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
          >
            <div className="about-badge">🤖 Powered by Advanced AI</div>
            <h1>About <em>RepoMind</em></h1>
            <p>
              A next-generation codebase intelligence system providing structured breakdowns, dependency mapping, security scanning, and context-aware chat.
            </p>
          </motion.div>

          <div className="about-feature-grid">
            {FEATURE_CARDS.map(({ icon: Icon, title, desc }, i) => (
              <motion.div
                key={title}
                className="summary-section about-feature-card"
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.4, delay: 0.1 + i * 0.08, ease: [0.16, 1, 0.3, 1] }}
              >
                <div className="about-feature-icon"><Icon /></div>
                <h2>{title}</h2>
                <p className="summary-text" style={{ fontSize: '0.9rem', margin: 0 }}>{desc}</p>
              </motion.div>
            ))}
          </div>

          <motion.div
            className="summary-section about-how-it-works"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.2, ease: [0.16, 1, 0.3, 1] }}
          >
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
          </motion.div>

          <motion.div
            className="summary-section about-stack"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.3, ease: [0.16, 1, 0.3, 1] }}
          >
            <h2>The Tech Stack</h2>
            <div className="about-stack-tags">
              {TECH_STACK.map((tech) => (
                <span key={tech} className="tech-tag">{tech}</span>
              ))}
            </div>
          </motion.div>
        </div>
      </div>
    </div>
    </>
  );
}
