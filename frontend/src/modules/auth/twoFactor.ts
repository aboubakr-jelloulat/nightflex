import type { SecondFactorProof } from './api';

export function emptyProof(method: 'email_code' = 'email_code'): SecondFactorProof { return { method, code: '' }; }

export function validProof(proof: SecondFactorProof): boolean {
  return /^[0-9]{6}$/.test(proof.code.trim());
}
