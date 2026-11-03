import type { SecondFactorProof } from '../../modules/auth/api';
import { useId } from 'react';
import { Input } from './Input';

export function SecondFactorInput({ value, onChange, disabled = false, showHint = true }: {
  value: SecondFactorProof; onChange: (proof: SecondFactorProof) => void; disabled?: boolean; showHint?: boolean;
}) {
  const hintId = useId();
  return <div className="space-y-2">
    <Input label="Email verification code" name="second-factor-code"
      type="text" autoComplete="one-time-code" inputMode="numeric"
      maxLength={6} required value={value.code} disabled={disabled} aria-describedby={showHint ? hintId : undefined}
      onChange={(event) => onChange({ ...value, code: event.target.value })} />
    {showHint && <p id={hintId} className="text-xs text-[#9A9AA0]">Enter the six-digit code from your Nightflex email.</p>}
  </div>;
}
