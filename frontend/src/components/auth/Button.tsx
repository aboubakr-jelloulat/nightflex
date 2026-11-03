import type { ButtonHTMLAttributes, ReactNode } from 'react';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'danger';
  isLoading?: boolean;
  children: ReactNode;
}

export function Button({ variant = 'primary', isLoading, children, className = '', disabled, ...props }: ButtonProps) {
  const base = 'h-[52px] px-6 rounded-none cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white font-semibold text-[15px] transition-all disabled:opacity-50 disabled:cursor-not-allowed';
  const variants = {
    primary: 'bg-[#C62828] text-white hover:bg-[#b71c1c]',
    secondary: 'bg-[#1A1A1D] border border-[#85858B] text-[#F5F5F5] hover:bg-[#2A2A2E]',
    danger: 'bg-[#B42318] text-white hover:bg-[#8F1C13]',
  };

  return (
    <button
      className={`${base} ${variants[variant]} ${className}`}
      aria-busy={isLoading || undefined}
      disabled={disabled || isLoading}
      {...props}
    >
      {isLoading ? 'Loading...' : children}
    </button>
  );
}
