import { useState, type InputHTMLAttributes } from 'react';
import { Input } from './Input';
import type { ValidationResult } from '../../lib/validation';

interface FormFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'onChange'> {
  label: string;
  value: string;
  validate: (value: string) => ValidationResult;
  onChange: (value: string) => void;
  type?: string;
}

export function FormField({ label, value, validate, onChange, type = 'text', onBlur, ...rest }: FormFieldProps) {
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function handleBlur(event: React.FocusEvent<HTMLInputElement>) {
    setTouched(true);
    const result = validate(value);
    setError(result.valid ? null : result.message);
    onBlur?.(event);
  }

  function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const newValue = e.target.value;
    onChange(newValue);
    if (touched) {
      const result = validate(newValue);
      setError(result.valid ? null : result.message);
    }
  }

  return (
    <Input
      label={label}
      type={type}
      value={value}
      onChange={handleChange}
      onBlur={handleBlur}
      error={error ?? undefined}
      {...rest}
    />
  );
}
