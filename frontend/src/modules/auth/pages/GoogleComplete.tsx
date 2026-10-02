import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { AuthLayout } from '../../../components/auth/AuthLayout';
import { Alert } from '../../../components/auth/Alert';
import { Button } from '../../../components/auth/Button';
import { FormField } from '../../../components/auth/FormField';
import { validateName, validateUsername } from '../../../lib/validation';
import { finishGoogleLogin, getGoogleSession, registerWithGoogle, type GoogleSession, type TokenResponse } from '../api';

type Handoff = { session: GoogleSession; tokens?: TokenResponse };

export function GoogleComplete() {
  const { isAuthenticated, acceptGoogleSession } = useAuth();
  const [session, setSession] = useState<GoogleSession | null>(null);
  const [username, setUsername] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const pending = useRef<Promise<Handoff> | null>(null);
  const mounted = useRef(false);
  const submitting = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    if (isAuthenticated) return;
    let active = true;
    // One handoff even when Strict Mode replays this effect.
    pending.current ??= getGoogleSession().then(async (data) => ({
      session: data,
      tokens: data.status === 'login' ? await finishGoogleLogin(data.csrf_token) : undefined,
    }));
    void pending.current.then(({ session: data, tokens }) => {
      if (!active) return;
      if (tokens) {
        acceptGoogleSession(tokens);
        return;
      }
      setSession(data);
      setFirstName(data.first_name);
      setLastName(data.last_name);
    }).catch((err: unknown) => {
      if (active) setError(err instanceof Error ? err.message : 'Google sign-in failed. Please start again.');
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [isAuthenticated, acceptGoogleSession]);

  if (isAuthenticated) return <Navigate to="/dashboard" replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!session || submitting.current) return;
    const validation = [validateUsername(username.trim()), validateName(firstName), validateName(lastName)];
    const invalid = validation.find((result) => !result.valid);
    if (invalid) { setError(invalid.message); return; }
    submitting.current = true;
    setSaving(true);
    setError(null);
    try {
      const tokens = await registerWithGoogle({
        username: username.trim(), first_name: firstName.trim(), last_name: lastName.trim(),
      }, session.csrf_token);
      if (mounted.current) acceptGoogleSession(tokens);
    } catch (err) {
      if (mounted.current) setError(err instanceof Error ? err.message : 'Could not create your account. Please try again.');
    } finally {
      submitting.current = false;
      if (mounted.current) setSaving(false);
    }
  }

  return (
    <AuthLayout>
      <h1 className="text-[28px] font-bold text-[#F5F5F5] mb-2">
        {session ? 'Complete your profile' : 'Google sign-in'}
      </h1>
      {loading && <p role="status" className="text-[#9A9AA0]">Completing Google sign-in…</p>}
      {error && <div className="my-4"><Alert variant="error">{error}</Alert></div>}
      {session && !loading && (
        <>
          <p className="text-sm text-[#9A9AA0] mb-6">Choose your Nightflex username and confirm your name. You’ll sign in with Google.</p>
          <form onSubmit={submit} noValidate className="space-y-4">
            <FormField label="Username" value={username} onChange={setUsername} validate={validateUsername} disabled={saving} />
            <FormField label="First name" value={firstName} onChange={setFirstName} validate={validateName} disabled={saving} />
            <FormField label="Last name" value={lastName} onChange={setLastName} validate={validateName} disabled={saving} />
            <Button type="submit" isLoading={saving} className="w-full">Create account</Button>
          </form>
        </>
      )}
      {!loading && <p className="mt-6 text-center"><Link to="/login" className="text-[#E5342A]">Back to sign in</Link></p>}
    </AuthLayout>
  );
}
