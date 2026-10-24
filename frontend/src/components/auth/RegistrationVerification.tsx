import { useRef, useState, type FormEvent } from 'react';
import { EmailCodeInput } from './EmailCodeInput';
import { Alert } from './Alert';
import { Button } from './Button';
import { ApiError } from '../../lib/client';
import { useExpiry } from '../../hooks/auth/useExpiry';
import { cancelRegistration, getRegistrationSession, resendRegistrationCode, verifyRegistration,
  type RegistrationSession, type TokenResponse, type SecondFactorProof } from '../../modules/auth/api';

type VerificationSession = Omit<RegistrationSession, 'registration'> & { registration?: RegistrationSession['registration'] };
type Operations = {
  load: () => Promise<VerificationSession | null>;
  verify: (csrf: string, code: string) => Promise<TokenResponse>;
  resend: (csrf: string) => Promise<VerificationSession>;
  cancel: (csrf: string) => Promise<void>;
};
const registrationOperations: Operations = {
  load: getRegistrationSession, verify: verifyRegistration, resend: resendRegistrationCode, cancel: cancelRegistration,
};

export function RegistrationVerification({ session, onVerified, onBack, operations = registrationOperations,
  restartLabel = 'Change email or start again' }: {
  session: VerificationSession; onVerified: (tokens: TokenResponse) => void;
  onBack: (destination: 'form' | 'login', message?: string, details?: RegistrationSession['registration']) => void;
  operations?: Operations; restartLabel?: string;
}) {
  const [{ current, receivedAt }, setSnapshot] = useState(() => ({ current: session, receivedAt: Date.now() }));
  const [proof, setProof] = useState<SecondFactorProof>({ method: 'email_code', code: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const submitting = useRef(false);
  const [retry, setRetry] = useState({ seconds: 0, at: Date.now() });
  const [terminal, setTerminal] = useState(false);
  const retryRemaining = useExpiry(retry.seconds, retry.at);
  const lifetime = useExpiry(current.challenge_expires_in, receivedAt);

  function applySession(next: VerificationSession) {
    setSnapshot({ current: next, receivedAt: Date.now() });
    setProof({ method: 'email_code', code: '' });
    setNeedsRefresh(false);
  }

  async function recover(cause?: unknown) {
    const message = cause instanceof Error ? cause.message : null;
    if (cause instanceof ApiError) {
      if (cause.retryAfter) setRetry({ seconds: cause.retryAfter, at: Date.now() });
      if (['attempt_expired', 'restart_required', 'attempt_exhausted', 'request_rejected'].includes(cause.code ?? '')) {
        setTerminal(true); setNeedsRefresh(false); setError(cause.message); setProof({ method: 'email_code', code: '' }); return;
      }
    }
    setNeedsRefresh(true);
    setProof({ method: 'email_code', code: '' });
    try {
      const next = await operations.load();
      if (!next) {
        onBack('form', 'Registration is no longer available. Please start again, or sign in if you already completed it.', current.registration);
        return;
      }
      applySession(next);
      setError(next.csrf_token !== current.csrf_token
        ? 'Registration changed in another tab. Review the current details before continuing.' : message);
    } catch {
      setError(`${message ? message + ' ' : ''}Could not refresh registration. Check your connection and try again.`);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current || needsRefresh || terminal || retryRemaining > 0 || !lifetime || !/^\d{6}$/.test(proof.code.trim())) return;
    submitting.current = true; setBusy(true); setError(null);
    try {
      const tokens = await operations.verify(current.csrf_token, proof.code.trim());
      setProof({ method: 'email_code', code: '' });
      onVerified(tokens);
    } catch (err) {
      await recover(err);
    } finally { submitting.current = false; setBusy(false); }
  }

  async function cancel(destination: 'form' | 'login') {
    if (submitting.current || needsRefresh) return;
    submitting.current = true; setBusy(true); setError(null);
    try {
      await operations.cancel(current.csrf_token);
      onBack(destination, undefined, current.registration);
    } catch (err) {
      // Fetch the current draft, but never automatically cancel its new CSRF token.
      await recover(err);
    } finally { submitting.current = false; setBusy(false); }
  }

  async function refresh() {
    if (submitting.current) return;
    submitting.current = true; setBusy(true);
    try { await recover(); }
    finally { submitting.current = false; setBusy(false); }
  }

  return <div className="space-y-4">
    <h1 className="text-[28px] font-bold text-[#F5F5F5]">Verify your email</h1>
    <p className="text-sm text-[#9A9AA0]">Enter the code we emailed you to finish creating your Nightflex account.</p>
    {current.registration && <p className="text-sm text-[#9A9AA0]">Username: {current.registration.username}</p>}
    {error && <Alert variant="error">{error}</Alert>}
    {retryRemaining > 0 && <p role="status">Try again in {retryRemaining}s.</p>}
    {terminal && <a href="/login" className="text-[#E5342A]">Start sign-in again</a>}
    {needsRefresh && <Button type="button" variant="secondary" disabled={busy} onClick={() => { void refresh(); }}>
      Refresh registration
    </Button>}
    <form onSubmit={(event) => { void submit(event); }} className="space-y-4">
      <EmailCodeInput key={`${current.csrf_token}:${current.generation}`} challenge={current} receivedAt={receivedAt}
        value={proof} onChange={setProof} disabled={busy || needsRefresh || terminal || retryRemaining > 0}
        onResend={async () => {
          if (submitting.current || needsRefresh || terminal || retryRemaining > 0) return;
          submitting.current = true; setBusy(true); setError(null);
          try {
            applySession(await operations.resend(current.csrf_token));
          } catch (err) {
            await recover(err);
          } finally { submitting.current = false; setBusy(false); }
        }} />
      <Button type="submit" isLoading={busy} disabled={busy || needsRefresh || terminal || retryRemaining > 0 || !lifetime || !/^\d{6}$/.test(proof.code.trim())} className="w-full">
        Verify and create account
      </Button>
    </form>
    <div className="flex justify-between gap-4">
      <button type="button" disabled={busy || needsRefresh} className="text-[#E5342A]" onClick={() => { void cancel('form'); }}>{restartLabel}</button>
      <button type="button" disabled={busy || needsRefresh} className="text-[#E5342A]" onClick={() => { void cancel('login'); }}>Cancel registration</button>
    </div>
  </div>;
}
