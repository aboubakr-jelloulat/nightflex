import type { ButtonHTMLAttributes, ReactNode } from 'react';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'danger';
  isLoading?: boolean;
  children: ReactNode;
}

export function Button({ variant = 'primary', isLoading, children, className = '', disabled, ...props }: ButtonProps) {
  const base = 'h-[52px] px-6 rounded-full font-semibold text-[15px] transition-all disabled:opacity-50 disabled:cursor-not-allowed';
  const variants = {
    primary: 'bg-gradient-to-r from-[#E63946] to-[#C62828] text-white hover:from-[#d32f2f] hover:to-[#b71c1c] shadow-lg shadow-red-900/20',
    secondary: 'bg-[#1A1A1D] border border-[#2A2A2E] text-[#F5F5F5] hover:bg-[#2A2A2E]',
    danger: 'bg-[#E5342A] text-white hover:bg-[#d32f2f]',
  };

  return (
    <button
      className={`${base} ${variants[variant]} ${className}`}
      disabled={disabled || isLoading}
      {...props}
    >
      {isLoading ? 'Loading...' : children}
    </button>
  );
}
