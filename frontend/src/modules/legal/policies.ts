export const TERMS_VERSION = '2026-10-19';
export const PRIVACY_VERSION = '2026-10-19';
export const policyAcceptance = {
  policies_accepted: true,
  terms_version: TERMS_VERSION,
  privacy_version: PRIVACY_VERSION,
} as const;
export type PolicyAcceptance = typeof policyAcceptance;
