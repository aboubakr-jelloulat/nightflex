import type { SecondFactorProof } from '../../modules/auth/api';
import { Input } from './Input';

export function SecondFactorInput({ value, onChange, disabled = false, showHint = true }: {
  value: SecondFactorProof; onChange: (proof: SecondFactorProof) => void; disabled?: boolean; showHint?: boolean;
}) {
  return <div className="space-y-2">
    <Input label={value.method === 'email_code' ? 'Email verification code' : 'Authenticator code'} name="second-factor-code"
      type="text" autoComplete="one-time-code" inputMode="numeric"
      maxLength={6} required value={value.code} disabled={disabled}
      onChange={(event) => onChange({ ...value, code: event.target.value })} />
    {showHint && <p className="text-xs text-[#9A9AA0]">{value.method === 'email_code' ? 'Enter the six-digit code from your Nightflex email.' : 'Enter the six-digit code from your authenticator app.'}</p>}
  </div>;
}
