import { useId, type InputHTMLAttributes } from 'react';

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string;
}

export function Input({ label, error, className = '', id, ...props }: InputProps) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const errorId = `${inputId}-error`;
  return (
    <div className="space-y-[6px]">
      <label htmlFor={inputId} className="block text-sm font-medium text-[#9A9AA0]">{label}{props.required && ' (required)'}</label>
      <input
        className={`w-full h-[52px] px-4 bg-[#1A1A1D] border rounded-none text-[#F5F5F5] transition-colors ${
          error ? 'border-[#F87171]' : 'border-[#85858B]'
        } ${className}`}
        {...props}
        id={inputId}
        placeholder={undefined}
        aria-invalid={error ? true : props['aria-invalid']}
        aria-describedby={[props['aria-describedby'], error ? errorId : undefined].filter(Boolean).join(' ') || undefined}
      />
      {error && <p id={errorId} className="text-sm text-[#F87171]">{error}</p>}
    </div>
  );
}
