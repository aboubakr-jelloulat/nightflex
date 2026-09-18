import type { InputHTMLAttributes } from 'react';

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string;
}

export function Input({ label, error, className = '', ...props }: InputProps) {
  return (
    <div className="space-y-[6px]">
      <label className="block text-sm font-medium text-[#9A9AA0]">{label}</label>
      <input
        className={`w-full h-[52px] px-4 bg-[#1A1A1D] border rounded-xl text-[#F5F5F5] placeholder-[#8A8A8E] focus:outline-none focus:ring-2 focus:ring-[#E5342A] focus:border-[#E5342A] transition-colors ${
          error ? 'border-[#E5342A]' : 'border-[#2A2A2E]'
        } ${className}`}
        placeholder={label}
        {...props}
      />
      {error && <p className="text-sm text-[#E5342A]">{error}</p>}
    </div>
  );
}
