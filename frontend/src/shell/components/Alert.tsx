import type { ReactNode } from 'react';

interface AlertProps {
  variant: 'success' | 'error';
  children: ReactNode;
}

export function Alert({ variant, children }: AlertProps) {
  const variants = {
    success: 'bg-green-50 text-green-800 border-green-200',
    error: 'bg-red-50 text-red-800 border-red-200',
  };

  return (
    <div className={`p-3 rounded-lg border ${variants[variant]}`}>
      {children}
    </div>
  );
}
