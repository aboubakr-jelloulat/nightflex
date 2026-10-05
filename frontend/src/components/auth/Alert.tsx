import type { ReactNode } from 'react';

interface AlertProps {
  variant: 'success' | 'error';
  children: ReactNode;
}

export function Alert({ variant, children }: AlertProps) {
  const variants = {
    success: 'bg-[#1A2E1A] text-[#4ADE80] border-[#2A4A2A]',
    error: 'bg-[#2E1A1A] text-[#F87171] border-[#4A2A2A]',
  };

  return (
    <div role={variant === 'error' ? 'alert' : 'status'} className={`p-3 rounded-none border ${variants[variant]}`}>
      {children}
    </div>
  );
}
