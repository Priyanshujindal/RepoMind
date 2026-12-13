import { Helmet } from 'react-helmet';

const SEO = ({ title, description, path, image }) => {
  const baseUrl = 'https://repomind-three.vercel.app';
  const fullUrl = `${baseUrl}${path}`;
  const fullImageUrl = image ? `${baseUrl}${image}` : `${baseUrl}/og-image.png`;

  const defaultTitle = 'RepoMind — Understand Any GitHub Repository in Seconds';
  const defaultDescription = 'RepoMind — Understand any GitHub repository in seconds. Structured analysis of architecture, tech stack, and key files using AI-powered code comprehension.';

  return (
    <Helmet>
      <title>{title ? `${title} | RepoMind` : defaultTitle}</title>
      <meta name="title" content={title || defaultTitle} />
      <meta name="description" content={description || defaultDescription} />
      
      {/* Canonical URL */}
      <link rel="canonical" href={fullUrl} />
      
      {/* Open Graph / Facebook */}
      <meta property="og:type" content="website" />
      <meta property="og:url" content={fullUrl} />
      <meta property="og:title" content={title || defaultTitle} />
      <meta property="og:description" content={description || defaultDescription} />
      <meta property="og:image" content={fullImageUrl} />
      <meta property="og:site_name" content="RepoMind" />
      
      {/* Twitter */}
      <meta property="twitter:card" content="summary_large_image" />
      <meta property="twitter:url" content={fullUrl} />
      <meta property="twitter:title" content={title || defaultTitle} />
      <meta property="twitter:description" content={description || defaultDescription} />
      <meta property="twitter:image" content={fullImageUrl} />
    </Helmet>
  );
};

export default SEO;