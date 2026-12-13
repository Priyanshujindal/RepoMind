import { Link, useNavigate } from 'react-router-dom';
import Logo from '../components/Logo';
import SEO from '../components/SEO';
import { IconArrowRight } from '../components/Icons';

const FLOATING_REPOS = [
  { name: 'expressjs/express', left: '15%', delay: '0s', scale: 1.05 },
  { name: 'facebook/react', left: '42%', delay: '3.2s', scale: 1.15 },
  { name: 'vuejs/core', left: '62%', delay: '1.5s', scale: 0.95 },
  { name: 'tailwindlabs/tailwindcss', left: '28%', delay: '5.8s', scale: 1.1 },
  { name: 'django/django', left: '50%', delay: '4.5s', scale: 1.0 },
  { name: 'python/cpython', left: '22%', delay: '7.8s', scale: 0.9 },
  { name: 'golang/go', left: '55%', delay: '9.2s', scale: 1.0 },
  { name: 'nodejs/node', left: '38%', delay: '11.5s', scale: 1.05 },
  { name: 'microsoft/vscode', left: '48%', delay: '13s', scale: 0.98 },
];

export default function Home() {
  const navigate = useNavigate();

  function handleRepoClick(repoName) {
    const url = `https://github.com/${repoName}`;
    navigate('/dashboard', { state: { autoAnalyzeUrl: url } });
  }

  return (
    <>
      <SEO 
        title="Home"
        description="Translate complex repository architectures, frameworks, and workflows into beautiful interactive system maps with RepoMind's AI-powered code analysis."
        path="/"
      />
      <div className="home-shell">
        {/* Volumetric Light Shaft Visual Viewport */}
        <div className="skylight-viewport">
          <div className="skylight-frame" />
          <div className="volumetric-shaft" />

          {/* Floating Interactive Repository Tags */}
          {FLOATING_REPOS.map((repo, idx) => (
            <div
              key={idx}
              className="floating-repo-tag"
              onClick={() => handleRepoClick(repo.name)}
              style={{
                left: repo.left,
                animationDelay: repo.delay,
                '--item-scale': repo.scale,
              }}
            >
              📂 {repo.name}
            </div>
          ))}
        </div>

        {/* Top Navigation Header */}
        <header className="home-header">
          <Logo size="lg" />
          <nav className="home-nav">
            <Link to="/login" className="home-nav-signin">
              Sign In
            </Link>
            <Link to="/signup" className="home-nav-cta">
              Get Started
            </Link>
          </nav>
        </header>

        {/* Main Content Area */}
        <div className="home-hero">
          <div className="home-hero-inner">
            <h1
              className="home-hero-title"
              style={{ animation: 'fadeSlideUp 0.8s ease 0.4s both' }}
            >
              Shaping visual
              <br />
              narratives,
              <br />
              one <span className="home-hero-accent">pixel</span> at a time.
            </h1>

            <p
              className="home-hero-desc"
              style={{ animation: 'fadeSlideUp 0.8s ease 0.7s both' }}
            >
              Translate complex repository architectures, frameworks, and workflows into beautiful interactive system maps.
            </p>

            <button
              type="button"
              onClick={() => navigate('/signup')}
              className="home-hero-btn"
              style={{ animation: 'fadeSlideUp 0.8s ease 0.9s both' }}
            >
              Explore Work
              <IconArrowRight size={20} />
            </button>
          </div>
        </div>
      </div>
    </>
  );
}
