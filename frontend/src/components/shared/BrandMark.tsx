import React from 'react';
import { cn } from '@/utils';
import { useAuthStore } from '@/store/useAuthStore';
import { getImageUrl } from '@/api/client';

interface BrandMarkProps {
  size?: number;
  className?: string;
}

/**
 * 理想学同源矢量书页精灵徽标（暖橙渐变 + 展开书页托举造型）。
 * 若管理员在 /admin 上传了自定义品牌 Logo，则自动热切换展示上传图标。
 */
export const BrandMark: React.FC<BrandMarkProps> = ({ size = 38, className }) => {
  const logoUrl = useAuthStore((s) => s.bootstrap?.brand_logo_url);

  if (logoUrl) {
    return (
      <img
        src={getImageUrl(logoUrl)}
        alt="平台徽标"
        style={{ width: size, height: size }}
        className={cn('rounded-xl object-contain flex-shrink-0 shadow-sm', className)}
      />
    );
  }

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn('flex-shrink-0 drop-shadow-[0_6px_14px_rgba(228,101,37,0.28)]', className)}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="lxx-brand-grad" x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#F59445" />
          <stop offset="55%" stopColor="#E96D29" />
          <stop offset="100%" stopColor="#D95316" />
        </linearGradient>
        <linearGradient id="lxx-page-glow" x1="12" y1="34" x2="52" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#FFFDF9" />
          <stop offset="100%" stopColor="#FDE8D2" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="18" fill="url(#lxx-brand-grad)" />
      {/* 书页精灵圆润头部 */}
      <circle cx="32" cy="22" r="9.5" fill="#FFFDF9" />
      <rect x="28.3" y="19.3" width="2.4" height="4.8" rx="1.2" fill="#E46525" />
      <rect x="33.3" y="19.3" width="2.4" height="4.8" rx="1.2" fill="#E46525" />
      {/* 对称展开书页双翼 */}
      <path
        d="M12.5 42.5C17.8 35.8 25.2 34.4 32 37.6C38.8 34.4 46.2 35.8 51.5 42.5C46.3 46.8 39.2 47.6 32 44.3C24.8 47.6 17.7 46.8 12.5 42.5Z"
        fill="url(#lxx-page-glow)"
      />
      <path d="M32 37.6V44.3" stroke="#E46525" strokeOpacity="0.4" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
};

interface BrandLockupProps {
  compact?: boolean;
  onClick?: () => void;
  className?: string;
}

export const BrandLockup: React.FC<BrandLockupProps> = ({ compact = false, onClick, className }) => {
  const bootstrap = useAuthStore((s) => s.bootstrap);
  const name = bootstrap?.brand_name || '理想学 · 教师备课';
  const subtitle = bootstrap?.brand_subtitle || '把时间还给课堂，让每一节好课更从容';

  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'flex items-center gap-3 text-left group focus:outline-none',
        onClick ? 'cursor-pointer' : 'cursor-default',
        className
      )}
    >
      <BrandMark size={compact ? 34 : 38} className="transition-transform duration-200 group-hover:scale-[1.03]" />
      <div className="min-w-0">
        <div className="text-base md:text-[17px] font-bold tracking-tight text-foreground-primary leading-tight truncate">
          {name}
        </div>
        {!compact && (
          <div className="hidden sm:block text-[11px] text-foreground-tertiary leading-tight mt-0.5 truncate max-w-[230px]">
            {subtitle}
          </div>
        )}
      </div>
    </button>
  );
};
