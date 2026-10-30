import { useCallback, useEffect, useRef, useState } from 'react';
import * as api from '../api';
import { DeleteProfile } from '../components/DeleteProfile';
import { TwoFactorSettings } from '../components/TwoFactorSettings';
import { getTwoFactorStatus, type TwoFactorStatus, type EmailChallenge } from '../../auth/api';
import { SecurityFactorInput } from '../../../components/auth/SecurityFactorInput';
import { EmailChangeConfirmation, type EmailChangeConfirmationHandle } from '../components/EmailChangeConfirmation';
import { AuthDialog } from '../../../components/auth/AuthDialog';
import { emptyProof, validProof } from '../../auth/twoFactor';
import { useAuth } from '../../../hooks/auth/useAuth';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { AuthLayout } from '../../../components/auth/AuthLayout';
import { Button } from '../../../components/auth/Button';
import { Input } from '../../../components/auth/Input';
import { Alert } from '../../../components/auth/Alert';
import { Avatar } from '../../../components/auth/Avatar';
import { validateEmail, validateUsername, validateName } from '../../../lib/validation';
import { useCurrentProfile } from '../../../hooks/profile/useCurrentProfile';

function initials(firstName: string): string {
  return (firstName || '?').trim().charAt(0).toUpperCase();
}

export function Profile() {
  const { profile, isLoading, error, reloadProfile } = useCurrentProfile();
  return (
    <AuthLayout account>
      {isLoading ? <p role="status" className="text-[#9A9AA0]">Loading profile…</p> : profile ? (
        <ProfileForm key={profile.id} profile={profile} />
      ) : (
        <div className="space-y-4">
          <Alert variant="error">{error || 'Failed to load profile'}</Alert>
          <Button type="button" variant="secondary" onClick={reloadProfile}>Retry</Button>
        </div>
      )}
    </AuthLayout>
  );
}

function ProfileForm({ profile }: { profile: api.Profile }) {
  const { clearSession } = useAuth();
  const navigate = useNavigate();
  const [twoFactorStatus, setTwoFactorStatus] = useState<TwoFactorStatus | null>(null);
  const [twoFactorError, setTwoFactorError] = useState<string | null>(null);
  const [emailProof, setEmailProof] = useState(emptyProof);
  const [pendingEmail, setPendingEmail] = useState<EmailChallenge | null>(null);
  const [emailBusy, setEmailBusy] = useState(false);
  const [emailDialogOpen, setEmailDialogOpen] = useState(false);
  const [confirmationBusy, setConfirmationBusy] = useState(false);
  const emailConfirmation = useRef<EmailChangeConfirmationHandle>(null);
  const [factorBusy, setFactorBusy] = useState(false);
  const factorPending = useRef(false);
  const [notice, setNotice] = useState<string | null>(null);
  const submitting = useRef(false);
  const reloadTwoFactor = useCallback(async () => {
    try { const value = await getTwoFactorStatus(); setTwoFactorStatus(value); setTwoFactorError(null); }
    catch (err) { setTwoFactorError(err instanceof Error ? err.message : 'Could not load security settings.'); throw err; }
  }, []);
  useEffect(() => {
    let active = true;
    void getTwoFactorStatus().then((value) => { if (active) setTwoFactorStatus(value); })
      .catch((err: unknown) => { if (active) setTwoFactorError(err instanceof Error ? err.message : 'Could not load security settings.'); });
    return () => { active = false; };
  }, []);
  const [searchParams, setSearchParams] = useSearchParams();
  const connectionCode = searchParams.get('google_connection_error');
  const connectionMessages: Record<string, string> = {
    cancelled: 'Google connection update was cancelled. Your account was not deleted.',
    expired: 'Google connection update expired. Please try again.',
    account_mismatch: 'Choose the Google account already linked to this Nightflex profile.',
    credential_missing: 'Google did not provide the connection credential. Please retry and allow the requested access.',
    deletion_pending: 'Deletion is already in progress. Retry cleanup first.',
  };
  const connectionError = connectionCode ? connectionMessages[connectionCode] ?? 'Google connection update failed. Please try again.' : null;
  const clearConnectionMessage = () => setSearchParams((previous) => {
    const next = new URLSearchParams(previous);
    next.delete('google_connection_error'); next.delete('google_connection'); return next;
  }, { replace: true });
  const { avatarSrc, isSaving,
    updateProfile, uploadAvatar, deleteAvatar } = useCurrentProfile();
  const [username, setUsername] = useState(profile.username);
  const [firstName, setFirstName] = useState(profile.first_name);
  const [lastName, setLastName] = useState(profile.last_name);
  const [bio, setBio] = useState(profile.bio ?? '');
  const [email, setEmail] = useState(profile.email);
  const [emailPassword, setEmailPassword] = useState('');
  const [pendingPreview, setPendingPreview] = useState<string | null>(null);
  const previewRef = useRef<string | null>(null);
  const mounted = useRef(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const dirty = useRef(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (dirty.current) return;
    setUsername(profile.username);
    setFirstName(profile.first_name);
    setLastName(profile.last_name);
    setBio(profile.bio ?? '');
    setEmail(profile.email);
  }, [profile, saved]);

  function markEdited() {
    dirty.current = true;
    setSaved(false);
    setError(null);
  }

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (previewRef.current) URL.revokeObjectURL(previewRef.current);
      previewRef.current = null;
    };
  }, []);

  function clearPreview() {
    if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    previewRef.current = null;
    if (mounted.current) setPendingPreview(null);
  }

  const handleCancel = (unconfirmed = false) => {
    if (isSaving || emailBusy || factorPending.current) return;
    setNotice(unconfirmed ? 'You left verification. Server cancellation was not confirmed; the pending request may remain valid until it expires.' : null);
    setPendingEmail(null);
    setEmailDialogOpen(false); setConfirmationBusy(false);
    if (profile) {
      setUsername(profile.username);
      setFirstName(profile.first_name);
      setLastName(profile.last_name);
      setBio(profile.bio ?? '');
      setEmail(profile.email);
      setEmailPassword('');
      setEmailProof(emptyProof());
    }
    clearPreview();
    setError(null);
    setSaved(false);
    dirty.current = false;
  };

  const emailChanged = email.trim().toLowerCase() !== profile.email.toLowerCase();

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>, confirmEmail = false) => {
    event.preventDefault();
    if (isSaving || submitting.current || factorPending.current || pendingEmail) return;
    const emailResult = validateEmail(email);
    if (!emailResult.valid) { setError(emailResult.message); return; }
    const usernameResult = validateUsername(username.trim());
    if (!usernameResult.valid) {
      setError(usernameResult.message);
      return;
    }
    for (const [label, value] of [['First name', firstName], ['Last name', lastName]]) {
      const result = validateName(value);
      if (!result.valid) { setError(`${label}: ${result.message}`); return; }
    }
    if (emailChanged && profile.email_change_unavailable_reason) {
      setError(profile.email_change_unavailable_reason); return;
    }
    if (emailChanged && !confirmEmail) { setError(null); setEmailDialogOpen(true); return; }
    if (emailChanged && !emailPassword) {
      setError('Enter your current password to change email');
      return;
    }
    if (emailChanged && (!twoFactorStatus || (twoFactorStatus.enabled && !validProof(emailProof)))) {
      setError(twoFactorStatus ? 'Enter your verification code to change email.' : 'Load your security settings before changing email.');
      return;
    }
    setSaved(false);
    setError(null);

    let detailsSaved = false;
    setNotice(null);
    submitting.current = true; setEmailBusy(true);
    try {
      const draft: api.ProfileUpdateRequest = {
        username: username.trim(),
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        bio: bio.trim() ? bio.trim() : null,
      };
      const detailsChanged = draft.username !== profile.username || draft.first_name !== profile.first_name
        || draft.last_name !== profile.last_name || draft.bio !== profile.bio;
      if (detailsChanged) {
        if (!(await updateProfile(draft)) || !mounted.current) return;
        detailsSaved = true;
      }
      if (emailChanged) {
        const challenge = await api.startEmailChange(email.trim(), { password: emailPassword,
          ...(twoFactorStatus?.enabled ? { second_factor: { ...emailProof, code: emailProof.code.trim() } } : {}) });
        if (!mounted.current) return;
        setPendingEmail(challenge); setEmailPassword('');
        if (detailsSaved) setNotice('Profile details saved. Your email stays unchanged until verification succeeds.');
        return;
      }
      setEmailPassword('');
      setSaved(true);
      dirty.current = false;
    } catch (err) {
      if (mounted.current) {
        setError(err instanceof Error ? err.message : 'Failed to update profile');
        if (detailsSaved) setNotice('Profile details saved. The email change did not finish; your current email remains active.');
      }
    } finally {
      submitting.current = false; setEmailBusy(false);
      if (emailChanged && mounted.current) { setEmailPassword(''); setEmailProof((current) => ({ ...current, code: '' })); }
    }
  };

  function closeEmailDialog() {
    if (submitting.current || emailBusy || factorPending.current || confirmationBusy) return;
    if (pendingEmail) emailConfirmation.current?.cancel();
    else { setEmailDialogOpen(false); setEmailPassword(''); setEmailProof(emptyProof()); setError(null); }
  }

  const handleFileSelect = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file || isSaving) return;
    const validationError = api.validateAvatar(file);
    if (validationError) {
      setError(validationError);
      return;
    }
    setError(null);
    clearPreview();
    previewRef.current = URL.createObjectURL(file);
    setPendingPreview(previewRef.current);
    try {
      await uploadAvatar(file);
    } catch (err) {
      if (mounted.current) setError(err instanceof Error ? err.message : 'Failed to upload avatar');
    } finally {
      clearPreview();
    }
  };

  const handleRemoveAvatar = async () => {
    if (isSaving) return;
    setError(null);
    try {
      if (await deleteAvatar()) clearPreview();
    } catch (err) {
      if (mounted.current) setError(err instanceof Error ? err.message : 'Failed to remove avatar');
    }
  };

  const displayAvatarSrc = pendingPreview || avatarSrc;

  return (
    <section className="space-y-6">
      <header>
        <h1 className="text-[28px] font-bold text-[#F5F5F5]">Your profile</h1>
        <p className="mt-2 text-sm text-[#9A9AA0]">Manage your account details.</p>
      </header>

      {connectionError && <Alert variant="error">{connectionError}</Alert>}
      {searchParams.get('google_connection') === 'updated' && <Alert variant="success">Google connection updated. You can now continue account deletion.</Alert>}
      {!emailDialogOpen && error && <Alert variant="error">{error}</Alert>}
      {notice && <Alert variant="success">{notice}</Alert>}
      {saved && <Alert variant="success">Profile updated</Alert>}
      {isSaving && <p role="status" className="text-sm text-[#9A9AA0]">Saving…</p>}

      <form
        onSubmit={handleSubmit}
        noValidate
        onChange={markEdited}
        aria-busy={isSaving}
        className="space-y-5"
      >
        <fieldset disabled={isSaving || emailBusy || factorBusy || !!pendingEmail} className="space-y-5">
          <legend className="sr-only">Profile details</legend>
          <div className="flex flex-wrap items-center gap-4">
            <Avatar src={displayAvatarSrc} initials={initials(firstName)} />
            <div className="flex flex-col gap-2">
              <div className="flex flex-wrap gap-3">
                <Button variant="secondary"
                  type="button"
                  disabled={isSaving}
                  onClick={() => fileInputRef.current?.click()}
                >
                  {profile.has_avatar ? 'Change photo' : 'Upload photo'}
                </Button>
                {profile.has_avatar && (
                  <Button variant="danger"
                    type="button"
                    disabled={isSaving}
                    onClick={handleRemoveAvatar}
                  >
                    Remove
                  </Button>
                )}
              </div>
              <span className="text-[12px] text-[#8A8A8E]">
                JPEG, PNG or WebP · up to 2MB
              </span>
            </div>
          </div>
          <input
            ref={fileInputRef}
            type="file"
            disabled={isSaving}
            accept="image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={(event) => { event.stopPropagation(); void handleFileSelect(event); }}
          />
          <Input
            label="Username"
            name="username"
            autoComplete="username"
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
          <Input
            label="Email"
            name="email"
            autoComplete="off"
            type="email"
            value={email}
            disabled={!!profile.email_change_unavailable_reason}
            onChange={(e) => { setEmail(e.target.value); setEmailProof(emptyProof()); }}
            required
          />
          {profile.email_change_unavailable_reason && <p className="text-sm text-[#9A9AA0]">{profile.email_change_unavailable_reason}</p>}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="First name"
              name="first_name"
              autoComplete="given-name"
              value={firstName}
              onChange={(e) => setFirstName(e.target.value)}
              required
            />
            <Input
              label="Last name"
              name="last_name"
              autoComplete="family-name"
              value={lastName}
              onChange={(e) => setLastName(e.target.value)}
              required
            />
          </div>
          <div className="space-y-[6px]">
            <label htmlFor="profile-bio" className="block text-sm font-medium text-[#9A9AA0]">Bio</label>
            <textarea
              id="profile-bio"
              name="bio"
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              maxLength={2000}
              rows={4}
              className="w-full px-4 py-3 bg-[#1A1A1D] border border-[#2A2A2E] rounded-none text-[#F5F5F5] transition-colors"
            />
          </div>
          <p className="text-sm text-[#9A9AA0]">
            Member since {new Date(profile.created_at).toLocaleDateString()}
          </p>
          <div className="flex flex-wrap gap-3">
            <Button type="submit" isLoading={isSaving}>Save changes</Button>
            <Button type="button" variant="secondary" onClick={() => handleCancel()}>Cancel</Button>
          </div>
        </fieldset>
      </form>
      <AuthDialog open={emailDialogOpen} title={pendingEmail ? 'Verify your new email' : 'Confirm email change'}
        description={pendingEmail ? 'Enter the code sent to your new email address.' : `Confirm your account to change your email to ${email.trim()}.`}
        busy={emailBusy || factorBusy || confirmationBusy} onCancel={closeEmailDialog}>
      {pendingEmail ? <EmailChangeConfirmation ref={emailConfirmation} onBusyChange={setConfirmationBusy}
        key={pendingEmail.challenge_token} challenge={pendingEmail} email={email} onCancel={handleCancel}
        onSignIn={() => { clearSession(); navigate('/login', { replace: true, state: { message: 'Sign in again to check your current account email.' } }); }}
        onConfirmed={() => {
          try { sessionStorage.setItem('nightflex:email-updated', '1'); } catch { /* Notification is optional. */ }
          clearSession(); navigate('/login', { replace: true, state: { message: 'Email updated. Sign in again to continue.' } });
        }} /> : <form onSubmit={event => { void handleSubmit(event, true); }} className="space-y-4">
        {error && <Alert variant="error">{error}</Alert>}
        <Input label="Current password" name="password" type="password" autoComplete="current-password" required maxLength={128}
          disabled={emailBusy || factorBusy} value={emailPassword} onChange={event => setEmailPassword(event.target.value)} />
        {twoFactorStatus?.enabled && <SecurityFactorInput key={email.trim()} purpose="email_change" targetEmail={email.trim()}
          value={emailProof} onChange={setEmailProof} onBusyChange={value => { factorPending.current = value; setFactorBusy(value); }} disabled={emailBusy} />}
        {!twoFactorStatus && <p role="status">{twoFactorError || 'Loading verification settings…'}</p>}
        {!twoFactorStatus && twoFactorError && <Button type="button" variant="secondary" onClick={() => { void reloadTwoFactor().catch(() => {}); }}>Retry</Button>}
        <div className="flex flex-wrap gap-3">
          <Button type="submit" isLoading={emailBusy} disabled={!emailPassword || !twoFactorStatus || factorBusy || (twoFactorStatus.enabled && !validProof(emailProof))}>Confirm</Button>
          <Button type="button" variant="secondary" disabled={emailBusy || factorBusy} onClick={closeEmailDialog}>Cancel</Button>
        </div>
      </form>}
      </AuthDialog>
      <TwoFactorSettings status={twoFactorStatus} statusError={twoFactorError} onRefresh={reloadTwoFactor} />
      <div className="border-t border-[#343438] pt-5">
        <DeleteProfile onOpen={clearConnectionMessage} twoFactorStatus={twoFactorStatus} />
      </div>
    </section>
  );
}
