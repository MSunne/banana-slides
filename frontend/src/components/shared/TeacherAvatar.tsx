import React from 'react';
import { cn } from '@/utils';
import { getImageUrl } from '@/api/client';

export const PRESET_AVATAR_STYLES: Record<string, { bg: string; fg: string; label: string }> = {
  'preset:warm-book': { bg: '#FDF3E7', fg: '#D95F22', label: '书卷暖橙' },
  'preset:sage-chalk': { bg: '#ECFDF5', fg: '#0F766E', label: '青松板书' },
  'preset:indigo-star': { bg: '#EEF2FF', fg: '#3730A3', label: '星图深蓝' },
  'preset:amber-lamp': { bg: '#FFFBEB', fg: '#B45309', label: '案头暖灯' },
  'preset:rose-ink': { bg: '#FFF1F2', fg: '#BE123C', label: '朱砂批注' },
  'preset:slate-lab': { bg: '#F1F5F9', fg: '#334155', label: '理科实验' },
};

interface TeacherAvatarProps {
  avatarUrl?: string | null;
  name?: string;
  size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl';
  className?: string;
}

const SIZE_MAP = {
  xs: 'w-7 h-7 text-xs',
  sm: 'w-8 h-8 text-xs',
  md: 'w-10 h-10 text-sm',
  lg: 'w-14 h-14 text-lg',
  xl: 'w-20 h-20 text-2xl',
};

export const TeacherAvatar: React.FC<TeacherAvatarProps> = ({
  avatarUrl,
  name = '师',
  size = 'md',
  className,
}) => {
  const initial = (name || '师').trim().slice(0, 1);

  if (avatarUrl && !avatarUrl.startsWith('preset:')) {
    return (
      <img
        src={getImageUrl(avatarUrl)}
        alt={`${name}的头像`}
        className={cn(
          'rounded-full object-cover border border-border-primary flex-shrink-0 bg-background-secondary',
          SIZE_MAP[size],
          className
        )}
      />
    );
  }

  const preset = PRESET_AVATAR_STYLES[avatarUrl || 'preset:warm-book'] || PRESET_AVATAR_STYLES['preset:warm-book'];

  return (
    <div
      style={{ backgroundColor: preset.bg, color: preset.fg }}
      className={cn(
        'rounded-full flex items-center justify-center font-bold border border-black/5 flex-shrink-0 select-none',
        SIZE_MAP[size],
        className
      )}
      aria-label={`${name}的头像`}
    >
      {initial}
    </div>
  );
};
