interface AvatarProps {
  src?: string | null;
  initials: string;
  size?: number;
}

export function Avatar({ src, initials, size = 80 }: AvatarProps) {
  const style = { width: size, height: size };
  return (
    <div
      style={style}
      className="rounded-full overflow-hidden shrink-0 bg-[#1A1A1D] border border-[#2A2A2E] flex items-center justify-center select-none"
    >
      {src ? (
        <img src={src} alt="Avatar" className="w-full h-full object-cover" />
      ) : (
        <span
          className="text-[#E5342A] font-bold uppercase tracking-wide"
          style={{ fontSize: Math.max(14, size * 0.42) }}
        >
          {initials}
        </span>
      )}
    </div>
  );
}
