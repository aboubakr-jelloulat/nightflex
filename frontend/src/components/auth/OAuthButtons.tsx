import { useId } from 'react';
import { Button } from './Button';

export function OAuthButtons() {
  const availabilityId = useId();

  return (
    <div className="mb-6">
      <div role="group" aria-label="Social sign-in" aria-describedby={availabilityId}
        className="grid grid-cols-1 min-[400px]:grid-cols-3 gap-3">
        {['Google', 'Facebook', '42 intra'].map((provider) => (
          <Button key={provider} type="button" variant="secondary" disabled className="w-full px-3">
            {provider}
          </Button>
        ))}
      </div>
      <p id={availabilityId} className="mt-3 text-center text-sm text-[#9A9AA0]">
        Social sign-in coming soon
      </p>
      <div className="mt-6 flex items-center gap-3 text-xs text-[#9A9AA0]">
        <span aria-hidden="true" className="h-px flex-1 bg-[#2A2A2E]" />
        <span>or continue with username</span>
        <span aria-hidden="true" className="h-px flex-1 bg-[#2A2A2E]" />
      </div>
    </div>
  );
}
