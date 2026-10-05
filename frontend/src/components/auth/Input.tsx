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
      <label htmlFor={inputId} className="block text-sm font-medium text-[#9A9AA0]">{label}</label>
      <input
        className={`w-full h-[52px] px-4 bg-[#1A1A1D] border rounded-none text-[#F5F5F5] focus:outline-none focus:ring-2 focus:ring-[#E5342A] focus:border-[#E5342A] transition-colors ${
          error ? 'border-[#E5342A]' : 'border-[#2A2A2E]'
        } ${className}`}
        {...props}
        id={inputId}
        placeholder={undefined}
        aria-invalid={error ? true : props['aria-invalid']}
        aria-describedby={[props['aria-describedby'], error ? errorId : undefined].filter(Boolean).join(' ') || undefined}
      />
      {error && <p id={errorId} className="text-sm text-[#E5342A]">{error}</p>}
    </div>
  );
}
