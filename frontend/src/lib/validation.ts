export type ValidationResult = { valid: boolean; message: string };

const ok: ValidationResult = { valid: true, message: '' };

// API and discovery results are untrusted input. Normalising control and bidi
// characters prevents invisible prompt/log injection and misleading UI labels
// while retaining ordinary international movie titles and user text.
const unsafeTextCharacters = /[\u0000-\u001F\u007F-\u009F\u202A-\u202E\u2066-\u2069]/g;

export function sanitizeSearchInput(value: string): string {
  return value.normalize('NFKC').replace(unsafeTextCharacters, '').slice(0, 100);
}

export function normalizeSearchQuery(value: string): string {
  return sanitizeSearchInput(value).replace(/\s+/g, ' ').trim();
}

export function sanitizeDisplayText(value: string | null | undefined, maxLength: number): string {
  return (value ?? '')
    .normalize('NFKC')
    .replace(unsafeTextCharacters, '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, maxLength);
}

export function validateEmail(value: string): ValidationResult {
  if (!value) return { valid: false, message: 'Email is required' };
  // The backend owns full email validation; allow international domains here.
  const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const email = value.trim();
  const [local, domain] = email.split('@');
  if (!re.test(email) || email.includes('..') || local.startsWith('.') || local.endsWith('.') || domain.split('.').some(part => part.startsWith('-') || part.endsWith('-'))) return { valid: false, message: 'Please enter a valid email address' };
  return ok;
}

export function validateUsername(value: string): ValidationResult {
  if (!value) return { valid: false, message: 'Username is required' };
  if (value.length < 3 || value.length > 50) {
    return { valid: false, message: 'Username must be 3-50 characters' };
  }
  if (!/^[a-zA-Z][a-zA-Z0-9_]*$/.test(value)) {
    return { valid: false, message: 'Username must start with a letter and contain only letters, digits, and underscores' };
  }
  return ok;
}

export function validateLoginIdentifier(value: string): ValidationResult {
  const identifier = value.trim();
  if (!identifier) return { valid: false, message: 'Email or username is required' };
  if (identifier.length > 255) return { valid: false, message: 'Email or username must be 255 characters or fewer' };
  return identifier.includes('@') ? validateEmail(identifier) : validateUsername(identifier);
}

export function validatePassword(value: string): ValidationResult {
  if (!value) return { valid: false, message: 'Password is required' };
  const length = Array.from(value).length;
  if (length < 8) {
    return { valid: false, message: 'Password must be at least 8 characters' };
  }
  if (length > 128) {
    return { valid: false, message: 'Password must be 128 characters or fewer' };
  }
  return ok;
}

export function validatePasswordConfirm(password: string, confirm: string): ValidationResult {
  if (!confirm) return { valid: false, message: 'Please confirm your password' };
  if (confirm !== password) return { valid: false, message: 'Passwords do not match' };
  return ok;
}

export function validateName(value: string): ValidationResult {
  if (/[\u0000-\u001F\u007F-\u009F\u2028\u2029\u202A-\u202E\u2066-\u2069]/.test(value)) {
    return { valid: false, message: 'Names must not contain control characters' };
  }
  const trimmed = value.trim();
  if (!trimmed || !/[^\p{C}\p{M}\s]/u.test(trimmed)) return { valid: false, message: 'Enter a visible name' };
  if (Array.from(trimmed).length > 50) {
    return { valid: false, message: 'Must be 50 characters or fewer' };
  }
  return ok;
}
