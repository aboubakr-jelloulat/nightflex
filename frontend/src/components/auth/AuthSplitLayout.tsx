import type { ReactNode } from 'react';

export function AuthSplitLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 min-h-0">
      <aside className="hidden lg:flex relative bg-[#0A0A0B] border-r border-[#2A2A2E] items-center justify-center overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-br from-[#0A0A0B] via-transparent to-[#1A0A0A] opacity-80" />
        <div className="absolute inset-0 bg-[repeating-linear-gradient(0deg,transparent,transparent_39px,#1a1a1d20_39px,#1a1a1d20_40px),repeating-linear-gradient(90deg,transparent,transparent_39px,#1a1a1d20_39px,#1a1a1d20_40px)]" />
        <div className="relative z-10 text-center px-12">
          <p className="text-[28px] font-bold text-[#E5342A] tracking-wider mb-2">Nightflex</p>
          <p className="text-[14px] text-[#9A9AA0]">Your next-gen streaming experience</p>
        </div>
      </aside>

      <section className="flex items-center justify-center px-6 py-10 lg:px-12 lg:py-0">
        {children}
      </section>
    </div>
  );
}
