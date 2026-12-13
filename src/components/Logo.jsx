export default function Logo({ size = 'md' }) {
  const iconSize = size === 'sm' ? 24 : size === 'lg' ? 32 : 28;
  const textSize = size === 'sm' ? '1rem' : size === 'lg' ? '1.35rem' : '1.15rem';

  return (
    <div className="logo" style={{ '--logo-text-size': textSize }}>
      <svg
        className="logo-mark"
        width={iconSize}
        height={iconSize}
        viewBox="0 0 32 32"
        fill="none"
        aria-hidden="true"
        style={{ color: 'var(--accent)' }}
      >
        {/* Brain Network / Repo Branch Logo Mark */}
        <path d="M16 6 C11 6 7 10 7 15 C7 20 11 23 16 23" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M16 6 C21 6 25 10 25 15 C25 20 21 23 16 23" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M16 6 V26" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
        <circle cx="11" cy="11" r="2" fill="currentColor" />
        <circle cx="21" cy="19" r="2" fill="currentColor" />
        <circle cx="16" cy="15" r="2.2" fill="#fbbf24" />
      </svg>
      <span className="logo-text" style={{ fontWeight: 800, letterSpacing: '-0.02em', fontFamily: 'var(--font-sans)' }}>RepoMind</span>
    </div>
  );
}
