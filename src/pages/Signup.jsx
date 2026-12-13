import { useState, useMemo } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useAuth } from '../contexts/AuthContext';
import Logo from '../components/Logo';
import SEO from '../components/SEO';
import { IconMail, IconLock, IconUser, IconEye, IconEyeOff, IconAlert, IconGitBranch, IconLayers, IconCode } from '../components/Icons';

const FEATURES = [
  { icon: IconGitBranch, text: 'Deconstruct codebase architectures visually' },
  { icon: IconLayers, text: 'Translate complex systems into narrative flows' },
  { icon: IconCode, text: 'Uncover file interactions and entry points' },
];

export default function Signup() {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [githubLoading, setGithubLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);

  const {
    signup,
    loginWithGithub,
    loginWithGithubRedirect,
    loginWithGoogle,
    loginWithGoogleRedirect
  } = useAuth();
  const navigate = useNavigate();

  const passwordStrength = useMemo(() => {
    if (!password) return { score: 0, label: '' };
    let score = 0;
    if (password.length >= 6) score++;
    if (password.length >= 10) score++;
    if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score++;
    if (/\d/.test(password)) score++;
    if (/[^A-Za-z0-9]/.test(password)) score++;

    if (score <= 1) return { score: 1, label: 'Weak' };
    if (score <= 2) return { score: 2, label: 'Fair' };
    if (score <= 3) return { score: 3, label: 'Good' };
    return { score: 4, label: 'Strong' };
  }, [password]);

  function getFirebaseErrorMessage(code) {
    const messages = {
      'auth/email-already-in-use': 'An account with this email already exists.',
      'auth/invalid-email': 'Please enter a valid email address.',
      'auth/weak-password': 'Password must be at least 6 characters.',
      'auth/operation-not-allowed': 'Email/password accounts are not enabled.',
      'auth/popup-closed-by-user': 'Sign-in popup was closed. Please try again.',
      'auth/popup-blocked': 'Sign-in popup was blocked by your browser. Redirecting you...',
      'auth/account-exists-with-different-credential':
        'An account already exists with this email using a different sign-in method.',
    };
    return messages[code] || 'An unexpected error occurred. Please try again.';
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');

    if (!name.trim()) {
      setError('Please enter your name.');
      return;
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }

    setLoading(true);
    try {
      await signup(email, password, name.trim());
      navigate('/dashboard');
    } catch (err) {
      setError(getFirebaseErrorMessage(err.code));
    } finally {
      setLoading(false);
    }
  }

  async function handleGithubSignup() {
    setError('');
    setGithubLoading(true);

    try {
      await loginWithGithub();
      navigate('/dashboard');
    } catch (err) {
      if (err.code === 'auth/popup-blocked') {
        setError('Popup blocked. Redirecting you to GitHub sign-in page...');
        try {
          await loginWithGithubRedirect();
          return;
        } catch (redirectErr) {
          setError(redirectErr.message || 'Redirect failed.');
        }
      } else {
        setError(getFirebaseErrorMessage(err.code));
      }
    } finally {
      setGithubLoading(false);
    }
  }

  async function handleGoogleSignup() {
    setError('');
    setGoogleLoading(true);

    try {
      await loginWithGoogle();
      navigate('/dashboard');
    } catch (err) {
      if (err.code === 'auth/popup-blocked') {
        setError('Popup blocked. Redirecting you to Google sign-in page...');
        try {
          await loginWithGoogleRedirect();
          return;
        } catch (redirectErr) {
          setError(redirectErr.message || 'Redirect failed.');
        }
      } else {
        setError(getFirebaseErrorMessage(err.code));
      }
    } finally {
      setGoogleLoading(false);
    }
  }

  function strengthBarClass(index) {
    if (index >= passwordStrength.score) return 'password-strength-bar';
    if (passwordStrength.score <= 1) return 'password-strength-bar active';
    if (passwordStrength.score <= 2) return 'password-strength-bar active medium';
    return 'password-strength-bar active strong';
  }

  return (
    <>
      <SEO 
        title="Sign Up"
        description="Create your RepoMind account to start analyzing GitHub repositories with AI-powered code intelligence and visual architecture mapping."
        path="/signup"
      />
      <div className="auth-page">
      <aside className="auth-brand">
        <Logo size="lg" />
        <motion.div
          className="auth-brand-content"
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
        >
          <h1>Shaping visual narratives, <em>one codebase</em> at a time</h1>
          <p className="auth-brand-desc">
            Translate complex repository architectures, frameworks, and workflows into beautiful interactive system maps.
          </p>
          <ul className="auth-features">
            {FEATURES.map(({ icon: Icon, text }, i) => (
              <motion.li
                key={text}
                initial={{ opacity: 0, x: -12 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.4, delay: 0.15 + i * 0.1 }}
              >
                <span className="auth-feature-icon"><Icon /></span>
                <span>{text}</span>
              </motion.li>
            ))}
          </ul>
        </motion.div>
        <p className="auth-brand-footer">Foldcraft Studio &mdash; Brand &amp; Visual Storytelling</p>
      </aside>

      <main className="auth-form-panel">
        <motion.div
          className="auth-container"
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
        >
          <div className="auth-header">
            <h2>Create your account</h2>
            <p>Get started in under a minute</p>
          </div>

          <div className="auth-card">
            <div className="auth-oauth-buttons">
              <button
                type="button"
                className="btn btn-google"
                onClick={handleGoogleSignup}
                disabled={googleLoading || githubLoading || loading}
                id="google-signup-btn"
              >
                {googleLoading ? (
                  <div className="btn-spinner" />
                ) : (
                  <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                    <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.1z" fill="#4285F4"/>
                    <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
                    <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05"/>
                    <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
                  </svg>
                )}
                <span>{googleLoading ? 'Connecting...' : 'Continue with Google'}</span>
              </button>

              <button
                type="button"
                className="btn btn-github"
                onClick={handleGithubSignup}
                disabled={githubLoading || googleLoading || loading}
                id="github-signup-btn"
              >
                {githubLoading ? (
                  <div className="btn-spinner" />
                ) : (
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2Z" />
                  </svg>
                )}
                <span>{githubLoading ? 'Connecting...' : 'Continue with GitHub'}</span>
              </button>
            </div>

            <div className="auth-divider">
              <span>or sign up with email</span>
            </div>

            {error && (
              <div className="auth-error" role="alert">
                <span className="auth-error-icon"><IconAlert /></span>
                <span className="auth-error-text">{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} noValidate>
              <div className="form-group">
                <label htmlFor="signup-name" className="form-label">Full Name</label>
                <div className="form-input-wrapper">
                  <input
                    id="signup-name"
                    type="text"
                    className="form-input"
                    placeholder="John Doe"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required
                    autoComplete="name"
                    disabled={loading}
                  />
                  <span className="form-input-icon"><IconUser /></span>
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="signup-email" className="form-label">Email</label>
                <div className="form-input-wrapper">
                  <input
                    id="signup-email"
                    type="email"
                    className="form-input"
                    placeholder="you@example.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    autoComplete="email"
                    disabled={loading}
                  />
                  <span className="form-input-icon"><IconMail /></span>
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="signup-password" className="form-label">Password</label>
                <div className="form-input-wrapper">
                  <input
                    id="signup-password"
                    type={showPassword ? 'text' : 'password'}
                    className="form-input"
                    placeholder="Min. 6 characters"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    autoComplete="new-password"
                    disabled={loading}
                  />
                  <span className="form-input-icon"><IconLock /></span>
                  <button
                    type="button"
                    className="password-toggle"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    tabIndex={-1}
                  >
                    {showPassword ? <IconEyeOff /> : <IconEye />}
                  </button>
                </div>
                {password && (
                  <>
                    <div className="password-strength">
                      {[0, 1, 2, 3].map((i) => (
                        <div key={i} className={strengthBarClass(i)} />
                      ))}
                    </div>
                    <div className="password-strength-label" style={{
                      color: passwordStrength.score <= 1 ? 'var(--error)'
                        : passwordStrength.score <= 2 ? 'var(--warning)'
                        : 'var(--success)'
                    }}>
                      {passwordStrength.label}
                    </div>
                  </>
                )}
              </div>

              <div className="form-group">
                <label htmlFor="signup-confirm" className="form-label">Confirm Password</label>
                <div className="form-input-wrapper">
                  <input
                    id="signup-confirm"
                    type={showConfirm ? 'text' : 'password'}
                    className="form-input"
                    placeholder="Re-enter your password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    required
                    autoComplete="new-password"
                    disabled={loading}
                  />
                  <span className="form-input-icon"><IconLock /></span>
                  <button
                    type="button"
                    className="password-toggle"
                    onClick={() => setShowConfirm(!showConfirm)}
                    aria-label={showConfirm ? 'Hide password' : 'Show password'}
                    tabIndex={-1}
                  >
                    {showConfirm ? <IconEyeOff /> : <IconEye />}
                  </button>
                </div>
              </div>

              <motion.button
                type="submit"
                className="btn btn-primary"
                disabled={loading || githubLoading}
                id="signup-submit-btn"
                whileHover={{ scale: loading || githubLoading ? 1 : 1.015 }}
                whileTap={{ scale: loading || githubLoading ? 1 : 0.98 }}
              >
                {loading ? (
                  <>
                    <div className="btn-spinner" />
                    <span>Creating account...</span>
                  </>
                ) : (
                  <span>Create Account</span>
                )}
              </motion.button>
            </form>
          </div>

          <div className="auth-footer">
            Already have an account? <Link to="/login">Sign in</Link>
          </div>
        </motion.div>
      </main>
    </div>
    </>
  );
}
