import React from 'react';
import { cn } from '@/utils';

interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
}

const TextareaComponent = React.forwardRef<HTMLTextAreaElement, TextareaProps>(({
  label,
  error,
  className,
  ...props
}, ref) => {
  return (
    <div className="w-full">
      {label && (
        <label className="block text-sm font-medium text-foreground-primary mb-1.5">
          {label}
        </label>
      )}
      <textarea
        ref={ref}
        className={cn(
          'w-full min-h-[120px] px-4 py-3 rounded-xl border border-border-primary bg-background-elevated',
          'focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400',
          'placeholder:text-foreground-tertiary transition-all resize-y',
          'text-sm text-foreground-primary leading-relaxed',
          error && 'border-red-400 focus:ring-red-400/30 focus:border-red-500',
          className
        )}
        {...props}
      />
      {error && <p className="mt-1 text-xs text-red-500">{error}</p>}
    </div>
  );
});

TextareaComponent.displayName = 'Textarea';

export const Textarea = React.memo(TextareaComponent);
