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
  const re = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
  if (!re.test(value)) return { valid: false, message: 'Please enter a valid email address' };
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

export function validatePassword(value: string): ValidationResult {
  if (!value) return { valid: false, message: 'Password is required' };
  if (value.length < 8) {
    return { valid: false, message: 'Password must be at least 8 characters' };
  }
  if (value.length > 128) {
    return { valid: false, message: 'Password must be 128 characters or fewer' };
  }
  if (!/[A-Z]/.test(value)) {
    return { valid: false, message: 'Password must contain at least one uppercase letter' };
  }
  if (!/[a-z]/.test(value)) {
    return { valid: false, message: 'Password must contain at least one lowercase letter' };
  }
  if (!/\d/.test(value)) {
    return { valid: false, message: 'Password must contain at least one digit' };
  }
  if (!/[!@#$%^&*(),.?":{}|<>]/.test(value)) {
    return { valid: false, message: 'Password must contain at least one special character' };
  }
  return ok;
}

export function validatePasswordConfirm(password: string, confirm: string): ValidationResult {
  if (!confirm) return { valid: false, message: 'Please confirm your password' };
  if (confirm !== password) return { valid: false, message: 'Passwords do not match' };
  return ok;
}

export function validateName(value: string): ValidationResult {
  const trimmed = value.trim();
  if (!trimmed) return { valid: false, message: 'This field is required' };
  if (trimmed.length > 50) {
    return { valid: false, message: 'Must be 50 characters or fewer' };
  }
  return ok;
}
