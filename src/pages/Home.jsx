import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, Menu, X } from 'lucide-react';
import Logo from '../components/Logo';
import SEO from '../components/SEO';

const NAV_LINKS = [
  { label: 'Home', href: '/' },
  { label: 'Projects', href: '#' },
  { label: 'Studio', href: '#' },
  { label: 'Reach Us', href: '#' },
];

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
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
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
      <div className="relative h-screen w-full overflow-hidden bg-[#030611] font-geist">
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

      {/* Top Left Brand Logo */}
      <header className="absolute top-0 left-0 z-30 p-6 md:p-12 lg:p-16">
        <Logo size="lg" />
      </header>

      {/* Main Content Area - Centered flow to push headline lower and pull CTA higher */}
      <div 
        className="relative z-10 flex h-screen flex-col justify-center pr-12 md:pr-20 lg:pr-24"
        style={{ paddingLeft: '12vw' }}
      >
        <div className="max-w-3xl mt-20">
          <h1
            className="text-3xl font-medium leading-[1.1] tracking-tight text-white sm:text-5xl md:text-6xl lg:text-7xl mb-8"
            style={{ animation: 'fadeSlideUp 0.8s ease 0.4s both' }}
          >
            Shaping visual
            <br />
            narratives,
            <br />
            one <span className="bg-gradient-to-r from-[#f97316] to-[#fbbf24] bg-clip-text text-transparent font-extrabold">pixel</span> at a time.
          </h1>

          <p
            className="mb-8 max-w-sm text-sm leading-relaxed text-slate-300 sm:max-w-lg sm:text-base md:text-lg"
            style={{ animation: 'fadeSlideUp 0.8s ease 0.7s both' }}
          >
            Translate complex repository architectures, frameworks, and workflows into beautiful interactive system maps.
          </p>
          
          <button
            type="button"
            onClick={() => navigate('/signup')}
            className="inline-flex items-center gap-4 rounded-full bg-gradient-to-r from-[#f97316] to-[#fbbf24] px-12 py-5 text-lg font-extrabold text-[#030611] transition-all hover:scale-105 hover:shadow-[0_0_30px_rgba(249,115,22,0.5)]"
            style={{ animation: 'fadeSlideUp 0.8s ease 0.9s both' }}
          >
            Explore Work
            <ArrowRight size={22} />
          </button>
        </div>
      </div>
    </div>
    </>
  );
}
