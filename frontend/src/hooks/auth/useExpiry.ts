import { useEffect, useState } from 'react';

export function useExpiry(seconds: number, receivedAt?: number) {
  const [initialDeadline] = useState(() => Date.now() + seconds * 1000);
  const deadline = receivedAt === undefined ? initialDeadline : receivedAt + seconds * 1000;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const tick = () => setNow(Date.now());
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [deadline]);
  return Math.max(0, Math.min(seconds, Math.ceil((deadline - now) / 1000)));
}
