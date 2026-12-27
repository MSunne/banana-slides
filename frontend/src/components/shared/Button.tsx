import React from 'react';
import { cn } from '@/utils';

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: 'sm' | 'md' | 'lg';
  loading?: boolean;
  icon?: React.ReactNode;
}

export const Button: React.FC<ButtonProps> = ({
  children,
  variant = 'primary',
  size = 'md',
  loading = false,
  icon,
  className,
  disabled,
  ...props
}) => {
  const baseStyles =
    'inline-flex items-center justify-center font-medium rounded-full transition-all duration-200 ' +
    'focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-400/70 focus-visible:ring-offset-2 ' +
    'focus-visible:ring-offset-background-primary disabled:opacity-50 disabled:cursor-not-allowed touch-manipulation select-none';

  const variants = {
    primary:
      'bg-gradient-to-r from-[#F28133] to-[#E45819] text-white shadow-brand ' +
      'hover:from-[#F07827] hover:to-[#D94F14] hover:-translate-y-0.5 active:translate-y-0',
    secondary:
      'bg-brand-pale dark:bg-brand-pale border border-brand-border text-brand-ink ' +
      'hover:bg-[#FBE7D0] dark:hover:bg-[#3A2A20]',
    ghost:
      'bg-transparent text-foreground-secondary hover:text-foreground-primary hover:bg-background-hover',
    danger:
      'bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900/50 text-red-600 dark:text-red-400 ' +
      'hover:bg-red-100 dark:hover:bg-red-950/70',
  };

  const sizes = {
    sm: 'h-8 px-3.5 text-sm',
    md: 'h-10 px-5 text-sm',
    lg: 'h-12 px-7 text-base font-semibold',
  };

  return (
    <button
      className={cn(baseStyles, variants[variant], sizes[size], className)}
      disabled={disabled || loading}
      {...props}
    >
      {loading && (
        <svg
          className="animate-spin -ml-1 mr-2 h-4 w-4"
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
        >
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path
            className="opacity-75"
            fill="currentColor"
            d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
          />
        </svg>
      )}
      {!loading && icon && <span className={children ? 'mr-1.5 flex items-center' : 'flex items-center'}>{icon}</span>}
      {children}
    </button>
  );
};
