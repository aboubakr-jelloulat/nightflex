import { useId } from 'react';

export function PolicyAgreement({ checked, onChange, error, disabled = false }: {
  checked: boolean; onChange: (value: boolean) => void; error?: string | null; disabled?: boolean;
}) {
  const id = useId();
  return <div className="space-y-2 text-sm text-[#B7B9C3]">
    <div className="flex items-start gap-3">
      <input id={id} type="checkbox" name="policies_accepted" required checked={checked} disabled={disabled}
        onChange={(event) => onChange(event.target.checked)} aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined} className="mt-1 h-4 w-4 shrink-0 accent-white" />
      <div>
        <label htmlFor={id}>I agree to the Terms of Service and acknowledge that I have read the Privacy Policy.</label>
        <p className="mt-2">
          <a href="/terms-of-service" target="_blank" rel="noopener noreferrer" className="underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-white">Terms of Service<span className="sr-only"> (opens in a new tab)</span></a>
          {' · '}
          <a href="/privacy-policy" target="_blank" rel="noopener noreferrer" className="underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-white">Privacy Policy<span className="sr-only"> (opens in a new tab)</span></a>
          <span className="block mt-1 text-xs">Links open in a new tab.</span>
        </p>
      </div>
    </div>
    {error && <p id={`${id}-error`} role="alert" className="text-[#F87171]">{error}</p>}
  </div>;
}
