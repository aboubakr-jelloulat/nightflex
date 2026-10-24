import { useEffect, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import './legal.css';
import { TERMS_VERSION, PRIVACY_VERSION } from './policies';

const contact = <a href="mailto:nightflex049@gmail.com">nightflex049@gmail.com</a>;
function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section><h2>{title}</h2>{children}</section>;
}

export function LegalPage({ document }: { document: 'terms' | 'privacy' }) {
  const terms = document === 'terms';
  const title = terms ? 'Terms of Service' : 'Privacy Policy';
  const version = terms ? TERMS_VERSION : PRIVACY_VERSION;
  const updated = new Intl.DateTimeFormat('en-US', {
    month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(`${version}T00:00:00Z`));
  useEffect(() => {
    const previous = window.document.title;
    window.document.title = `${title} | NIGHTFLEX`;
    window.scrollTo(0, 0);
    return () => { window.document.title = previous; };
  }, [title]);
  return <article className="legal-page" aria-labelledby="legal-title">
    <nav aria-label="Legal documents"><Link to="/terms-of-service" aria-current={terms ? 'page' : undefined}>Terms of Service</Link><Link to="/privacy-policy" aria-current={!terms ? 'page' : undefined}>Privacy Policy</Link></nav>
    <header><h1 id="legal-title">{title}</h1><p><em>Last updated: <time dateTime={version}>{updated}</time></em></p></header>
    {terms ? <>
      <p>Welcome to NIGHTFLEX, a movie discovery and streaming platform operated in Morocco. By using NIGHTFLEX, you agree to these Terms of Service.</p>
      <Section title="1. Accounts"><p>You must be at least 18 years old to use NIGHTFLEX. You agree to provide accurate registration information, keep your account secure, and maintain only one account. Third-party sign-in services are subject to their own terms.</p></Section>
      <Section title="2. Acceptable Use"><p>You agree not to:</p><ul><li>Post illegal, abusive, or infringing content.</li><li>Harass, threaten, or impersonate others.</li><li>Spam, distribute malware, or comourpromise platform security.</li><li>Scrape content or misuse our API.</li></ul></Section>
      <Section title="3. User Content"><p>You retain ownership of your content and grant NIGHTFLEX permission to store and display it on the platform. You must have the right to share anything you post.</p><p>We may remove content that violates these terms.</p></Section>
      <Section title="4. Movies and Third-Party Content"><p>Movie information and media may come from third parties. We do not guarantee their accuracy, completeness, or availability.</p><p>You are responsible for complying with applicable laws when accessing content.</p><p>To report copyright infringement, contact <strong>{contact}</strong>.</p></Section>
      <Section title="5. Service and Accounts"><p>NIGHTFLEX is provided "as is" and may be modified, interrupted, or discontinued, subject to applicable law.</p><p>We may suspend or terminate accounts that violate these terms. You may request account deletion through your profile settings. Data deletion is handled as described in our <a href="http://localhost:8008/privacy-policy">Privacy Policy</a>.</p></Section>
      <Section title="6. Liability"><p>To the extent permitted by law, NIGHTFLEX is not responsible for losses arising from service interruptions, data loss, or third-party services. Your mandatory consumer rights remain unaffected.</p></Section>
      <Section title="7. Changes to Terms"><p>We may update these terms and notify you of significant changes. Continued use constitutes acceptance where permitted by law.</p></Section>
      <Section title="8. Governing Law"><p>These terms are governed by Moroccan law, without affecting any mandatory legal protections that apply to you.</p></Section>
      <Section title="9. Contact"><p>For questions or legal inquiries, contact <strong>{contact}</strong>.</p></Section>
    </> : <>
      <p>This Privacy Policy explains how NIGHTFLEX, a movie discovery and streaming platform operated in Morocco, collects, uses, and protects your personal information.</p>
      <Section title="1. Information We Collect"><p>We collect the information necessary to operate NIGHTFLEX, including:</p><ul>
        <li><strong>Account:</strong> Name, username, email, and securely hashed password.</li>
        <li><strong>Profile:</strong> Avatar and biography.</li>
        <li><strong>Authentication:</strong> Third-party login information from Google, Facebook, or 42, along with verification and security records.</li>
        <li><strong>Activity:</strong> Comments, saved movies, watch history, and playback progress.</li>
        <li><strong>Technical:</strong> Necessary cookies, browser storage, and connection information such as IP addresses.</li>
        <li><strong>Consent records:</strong> Accepted policy versions and acceptance timestamps.</li>
      </ul><p>We do not sell your personal data or use it for advertising.</p></Section>
      <Section title="2. How We Use Your Data"><p>We use your information to:</p><ul>
        <li>Create, manage, and secure your account.</li>
        <li>Provide personalized features and save your activity.</li>
        <li>Enable authentication and account recovery.</li>
        <li>Maintain platform security and functionality.</li>
        <li>Record acceptance of our policies.</li>
      </ul></Section>
      <Section title="3. Profile Visibility"><p>Other logged-in users may see your name, username, avatar, biography, and public comments.</p><p>Your email address and password are never displayed publicly.</p></Section>
      <Section title="4. Third-Party Services"><p>NIGHTFLEX relies on third-party providers for authentication, email delivery, hosting, movie information, media, and fonts.</p><p>Some resources load directly in your browser, which may expose connection information to their providers. Media retrieval may also involve server-side torrent connections.</p><p>These providers operate under their own privacy policies.</p></Section>
      <Section title="5. Cookies and Storage"><p>We use essential cookies and browser storage to maintain sessions, support authentication, and remember temporary preferences.</p><p>We do not use advertising or tracking cookies. Disabling essential cookies may affect platform functionality.</p></Section>
      <Section title="6. Data Security and Retention"><p>We protect your information using hashed passwords, secure session cookies, and optional two-factor authentication.</p><p>We retain account information while your account is active. You may request deletion through your profile settings.</p><p>Completed deletion removes your profile, comments, saved movies, and watch history. Limited security records may remain temporarily to prevent unauthorized account restoration.</p></Section>
      <Section title="7. Your Rights"><p>You may access, update, or request deletion of your personal information through your account settings or by contacting <strong>{contact}</strong>.</p><p>We may verify your identity before processing requests.</p><p>You may also contact Morocco's <strong>Commission Nationale de contrôle de la protection des Données à caractère Personnel (CNDP)</strong> regarding data protection concerns.</p></Section>
      <Section title="8. Age Restrictions"><p>NIGHTFLEX is intended for users aged 18 and older. If we discover that we have collected personal information from someone under 18, we will take steps to delete it.</p></Section>
      <Section title="9. Policy Changes"><p>We may update this policy and notify you of significant changes. The date above indicates the latest revision.</p></Section>
      <Section title="10. Contact"><p>For privacy questions or data requests, contact <strong>{contact}</strong>.</p></Section>
    </>}
    <p className="legal-back"><Link to="/register">Go to registration</Link></p>
  </article>;
}
