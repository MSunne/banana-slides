import React from 'react';
import { cn } from '@/utils';

interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  hint?: string;
}

export const Input: React.FC<InputProps> = ({
  label,
  error,
  hint,
  className,
  ...props
}) => {
  return (
    <div className="w-full">
      {label && (
        <label className="block text-sm font-medium text-foreground-primary mb-1.5">
          {label}
        </label>
      )}
      <input
        className={cn(
          'w-full h-11 px-4 rounded-xl border border-border-primary bg-background-elevated',
          'focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400',
          'placeholder:text-foreground-tertiary transition-all',
          'text-sm text-foreground-primary',
          error && 'border-red-400 focus:ring-red-400/30 focus:border-red-500',
          className
        )}
        {...props}
      />
      {hint && !error && <p className="mt-1 text-xs text-foreground-tertiary">{hint}</p>}
      {error && <p className="mt-1 text-xs text-red-500">{error}</p>}
    </div>
  );
};
