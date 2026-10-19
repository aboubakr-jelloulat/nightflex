import { useEffect, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import './legal.css';

const contact = <a href="mailto:nightflex049@gmail.com">nightflex049@gmail.com</a>;
function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section><h2>{title}</h2>{children}</section>;
}

export function LegalPage({ document }: { document: 'terms' | 'privacy' }) {
  const terms = document === 'terms';
  const title = terms ? 'Terms of Service' : 'Privacy Policy';
  useEffect(() => {
    const previous = window.document.title;
    window.document.title = `${title} | NIGHTFLEX`;
    window.scrollTo(0, 0);
    return () => { window.document.title = previous; };
  }, [title]);
  return <article className="legal-page" aria-labelledby="legal-title">
    <nav aria-label="Legal documents"><Link to="/terms-of-service" aria-current={terms ? 'page' : undefined}>Terms of Service</Link><Link to="/privacy-policy" aria-current={!terms ? 'page' : undefined}>Privacy Policy</Link></nav>
    <header><h1 id="legal-title">{title}</h1><p>Last updated: <time dateTime="2026-10-10">October 10, 2026</time></p></header>
    {terms ? <>
      <p>Welcome to NIGHTFLEX. By creating an account, you agree to these terms. If you do not agree, please do not use the service.</p>
      <Section title="1. What NIGHTFLEX is"><p>NIGHTFLEX is a platform to discover movies, watch content, save favorites, and comment. It is operated by the NIGHTFLEX project in Morocco (“we”, “us”). Contact: {contact}.</p></Section>
      <Section title="2. Your account"><ul><li>You must be at least 18 years old.</li><li>Give accurate information when you register.</li><li>Keep your password secret. You are responsible for what happens on your account.</li><li>One person, one account.</li><li>You can sign up with email or with a supported third-party login (Google, Facebook, or 42). We do not control those services.</li></ul></Section>
      <Section title="3. Acceptable use"><p>Do not:</p><ul><li>Harass, threaten, or impersonate others.</li><li>Post illegal, hateful, or abusive content.</li><li>Spam or upload malware.</li><li>Try to break, overload, or bypass the security of the service.</li><li>Scrape or abuse our API.</li></ul></Section>
      <Section title="4. Your content"><p>You own what you post, including comments, profile information, and avatars. By posting, you give us permission to store and display it on NIGHTFLEX. Do not post anything you do not have the right to share.</p><p>We may remove content that breaks these terms.</p></Section>
      <Section title="5. Movie content"><p>Movie information and media come from third-party sources. We do not guarantee that any content is available, accurate, or complete. You are responsible for making sure that your use of any content is legal in your country.</p><p>If you are a rights holder and believe content on NIGHTFLEX infringes your rights, contact us at {contact} and we will review it.</p></Section>
      <Section title="6. Availability"><p>NIGHTFLEX is provided “as is”. It may be interrupted, changed, or discontinued at any time, without notice, subject to applicable law.</p></Section>
      <Section title="7. Suspension and deletion"><ul><li>We may suspend or delete accounts that break these terms.</li><li>You can request account deletion from your profile settings. Completed deletion removes your profile, comments, saved movies, and watch history, subject to the security records described in our <Link to="/privacy-policy">Privacy Policy</Link>.</li></ul></Section>
      <Section title="8. Liability"><p>To the extent allowed by law, we are not liable for losses resulting from using NIGHTFLEX, including unavailable content, lost data, or third-party services. Nothing here limits rights that the law gives you as a consumer.</p></Section>
      <Section title="9. Changes"><p>We may update these terms. If changes are important, we will notify you, for example by email or on the site. Continuing to use NIGHTFLEX after that means you accept the new terms, subject to any additional agreement required by applicable law.</p></Section>
      <Section title="10. Governing law"><p>These terms are governed by the laws of Morocco, without limiting mandatory protections that apply to you.</p></Section>
      <Section title="11. Contact"><p>Questions? Write to {contact}.</p></Section>
    </> : <>
      <p>This policy explains what personal data NIGHTFLEX collects, why, and what you can do about it. The operator is the NIGHTFLEX project in Morocco. Contact: {contact}.</p>
      <Section title="1. Data we collect">
        <div className="legal-table" role="region" aria-label="Personal data collected" tabIndex={0}><table><caption>Data used to operate NIGHTFLEX</caption><thead><tr><th scope="col">Data</th><th scope="col">Examples</th><th scope="col">Why</th></tr></thead><tbody>
          <tr><th scope="row">Account</th><td>Username, email, first and last names, and a password stored as a hash rather than plain text</td><td>Create and secure your account</td></tr>
          <tr><th scope="row">Profile</th><td>Avatar and biography</td><td>Display your profile</td></tr>
          <tr><th scope="row">Login providers</th><td>Provider name and ID, and available name, email, and avatar information from Google, Facebook, or 42; an encrypted Google credential where needed for disconnection</td><td>Support provider login and account management</td></tr>
          <tr><th scope="row">Security</th><td>Verification and password-reset records, sessions, and optional two-factor settings</td><td>Verify email, recover access, and protect accounts</td></tr>
          <tr><th scope="row">Activity</th><td>Comments, saved movies, watch history, and progress</td><td>Provide the features you use</td></tr>
          <tr><th scope="row">Technical</th><td>Necessary cookies and browser storage; connection information such as IP addresses processed when requests reach our servers</td><td>Keep you signed in and operate and protect the service</td></tr>
          <tr><th scope="row">Policy acceptance</th><td>Accepted Terms and Privacy Policy versions and the acceptance time</td><td>Record the terms accepted and notice presented when you create an account</td></tr>
        </tbody></table></div><p>We do not sell your personal data. We do not use it for advertising.</p>
      </Section>
      <Section title="2. What other users can see"><p>Other logged-in users can see your username, name, avatar, and bio through profile features. Your comments are displayed with identifying account information in the movie discussion features. Your email and password are not displayed to other users.</p></Section>
      <Section title="3. Third parties"><p>We use third-party services when needed to run NIGHTFLEX:</p><ul><li>Google, Facebook, and 42, if you choose to sign in with them.</li><li>An email provider to send verification, recovery, and security emails.</li><li>Movie data and media providers to fetch movie information and content. Content retrieval can involve server-side torrent connections. Some resources, such as artwork, may load directly in your browser.</li><li>Hosting and database providers to store and run the application.</li><li>Google Fonts: your browser may contact Google to load fonts.</li></ul><p>Direct browser requests disclose connection information, such as your IP address, to the resource provider. These services have their own privacy policies.</p></Section>
      <Section title="4. Cookies and storage"><p>We use storage needed to operate the service:</p><ul><li>A protected, HttpOnly session cookie, secured with HTTPS in production, to keep you signed in.</li><li>Temporary cookies for registration, provider sign-in, verification, and account deletion.</li><li>Browser session storage for movie context and temporary interface notices.</li></ul><p>We do not use advertising or tracking cookies. Blocking necessary cookies can prevent sign-in and account features from working.</p></Section>
      <Section title="5. Account data and deletion"><p>We keep account data to provide the service while your account is active. You can request deletion from your profile. Completed deletion removes your profile, comments, saved movies, and watch history. Provider disconnection or cleanup failures may require you to retry before deletion completes.</p><p>Limited security identifiers can remain to prevent old sign-in attempts or delayed requests from restoring deleted data. These include a deleted-user identifier and temporary hashed provider-identity markers. Contact us with questions about retained records.</p></Section>
      <Section title="6. Security"><p>We protect your data with hashed passwords, protected cookies, and optional two-factor authentication where enabled. No system is completely secure, so choose a strong, unique password.</p></Section>
      <Section title="7. Your rights"><p>You can view and edit your profile, request deletion from your account settings, or ask us for a copy of your data, a correction, or deletion by emailing {contact}. We may need to verify your identity before responding.</p><p>You may also contact Morocco’s Commission Nationale de contrôle de la protection des Données à caractère Personnel (CNDP) about personal-data concerns. Other rights may apply under the laws applicable to you.</p></Section>
      <Section title="8. Children"><p>NIGHTFLEX is not for anyone under 18. If we learn that we hold personal data from someone younger, we will take steps to delete it. Contact us if you believe this has happened.</p></Section>
      <Section title="9. Changes"><p>If we change this policy in an important way, we will notify you. The date at the top shows the latest version.</p></Section>
      <Section title="10. Contact"><p>Questions or requests: {contact}.</p></Section>
    </>}
    <p className="legal-back"><Link to="/register">Go to registration</Link></p>
  </article>;
}
