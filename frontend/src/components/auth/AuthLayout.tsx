import type { ReactNode } from 'react';

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <section className="flex flex-1 flex-col px-4 py-10 sm:px-6 sm:py-12">
      <div className="w-full max-w-[520px] mx-auto my-auto">
        {children}
      </div>
    </section>
  );
}
