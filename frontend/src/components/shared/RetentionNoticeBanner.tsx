import React, { useMemo } from 'react';
import { Clock, AlertTriangle, Download } from 'lucide-react';
import { useAuthStore } from '@/store/useAuthStore';
import { cn } from '@/utils';

export interface RetentionMeta {
  retentionDays: number;
  remainingDays: number | null;
  isUrgent: boolean;
  isExpired: boolean;
  expiresDateText: string | null;
}

const DAY_MS = 24 * 60 * 60 * 1000;

export function formatRetentionLabel(days: number): string {
  if (days === 14) return '两周（14 天）';
  return `${days} 天`;
}

export function computeRetentionMeta(params: {
  expiresAt?: string | null;
  createdAt?: string | null;
  retentionDays?: number;
  now?: number;
}): RetentionMeta {
  const retentionDays = Math.max(1, params.retentionDays ?? 14);
  const nowMs = params.now ?? Date.now();
  let expiresMs: number | null = null;

  if (params.expiresAt) {
    const parsed = Date.parse(params.expiresAt);
    if (!Number.isNaN(parsed)) {
      expiresMs = parsed;
    }
  } else if (params.createdAt) {
    const parsed = Date.parse(params.createdAt);
    if (!Number.isNaN(parsed)) {
      expiresMs = parsed + retentionDays * DAY_MS;
    }
  }

  if (expiresMs === null) {
    return {
      retentionDays,
      remainingDays: null,
      isUrgent: false,
      isExpired: false,
      expiresDateText: null,
    };
  }

  const diffMs = expiresMs - nowMs;
  const remainingDays = Math.max(0, Math.ceil(diffMs / DAY_MS));
  const expiresDate = new Date(expiresMs);
  const expiresDateText = `${expiresDate.getMonth() + 1}月${expiresDate.getDate()}日`;

  return {
    retentionDays,
    remainingDays,
    isUrgent: remainingDays <= 3,
    isExpired: diffMs <= 0,
    expiresDateText,
  };
}

export interface RetentionNoticeBannerProps {
  variant?: 'banner' | 'inline' | 'badge';
  expiresAt?: string | null;
  createdAt?: string | null;
  retentionDays?: number;
  className?: string;
}

export const RetentionNoticeBanner: React.FC<RetentionNoticeBannerProps> = ({
  variant = 'banner',
  expiresAt,
  createdAt,
  retentionDays: propRetentionDays,
  className,
}) => {
  const bootstrapDays = useAuthStore((s) => s.bootstrap?.file_retention_days);
  const effectiveDays = propRetentionDays ?? bootstrapDays ?? 14;

  const meta = useMemo(
    () =>
      computeRetentionMeta({
        expiresAt,
        createdAt,
        retentionDays: effectiveDays,
      }),
    [expiresAt, createdAt, effectiveDays]
  );

  const durationText = formatRetentionLabel(meta.retentionDays);

  if (variant === 'badge') {
    if (meta.remainingDays === null) {
      return (
        <span
          className={cn(
            'inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium border',
            'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/30 dark:text-amber-300 dark:border-amber-800/70',
            className
          )}
          title={`云端保存${durationText}，到期自动删除，请及时下载`}
        >
          <Clock size={11} />
          <span>保存 {meta.retentionDays} 天</span>
        </span>
      );
    }

    const urgentStyle = meta.isExpired
      ? 'bg-red-50 text-red-700 border-red-200 dark:bg-red-950/40 dark:text-red-300 dark:border-red-800/70'
      : meta.isUrgent
        ? 'bg-orange-50 text-orange-700 border-orange-200 dark:bg-orange-950/40 dark:text-orange-300 dark:border-orange-800/70'
        : 'bg-amber-50/80 text-amber-700 border-amber-200/80 dark:bg-amber-950/30 dark:text-amber-300 dark:border-amber-800/60';

    const label = meta.isExpired
      ? '即将自动清理，请立即下载'
      : meta.remainingDays <= 1
        ? '剩余不足 1 天到期'
        : `剩余 ${meta.remainingDays} 天到期`;

    return (
      <span
        className={cn(
          'inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium border whitespace-nowrap',
          urgentStyle,
          className
        )}
        title={
          meta.expiresDateText
            ? `预计 ${meta.expiresDateText} 自动清理，请制作完成后即时下载保存`
            : `云端保存${durationText}，到期自动删除`
        }
      >
        {meta.isUrgent ? <AlertTriangle size={11} /> : <Clock size={11} />}
        <span>{label}</span>
      </span>
    );
  }

  if (variant === 'inline') {
    const toneClass = meta.isUrgent
      ? 'bg-orange-50/90 border-orange-200 text-orange-800 dark:bg-orange-950/30 dark:border-orange-800/70 dark:text-orange-200'
      : 'bg-amber-50/85 border-amber-200/80 text-amber-800 dark:bg-amber-950/25 dark:border-amber-800/60 dark:text-amber-200';

    return (
      <div
        role="note"
        className={cn(
          'flex items-center gap-2 px-3 py-1.5 rounded-lg border text-xs leading-relaxed',
          toneClass,
          className
        )}
      >
        {meta.isUrgent ? (
          <AlertTriangle size={14} className="flex-shrink-0 text-orange-600 dark:text-orange-400" />
        ) : (
          <Clock size={14} className="flex-shrink-0 text-amber-600 dark:text-amber-400" />
        )}
        <span className="flex-1 min-w-0">
          {meta.remainingDays !== null ? (
            <>
              本课件云端仅保存<strong>{durationText}</strong>（
              {meta.isExpired
                ? '即将自动清理'
                : `剩余约 ${meta.remainingDays} 天，预计 ${meta.expiresDateText} 自动删除`}
              ），请制作完成后<strong>即时下载</strong>保存至本地。
            </>
          ) : (
            <>
              云端文件仅保存<strong>{durationText}</strong>，到期后系统自动删除，请制作完成后<strong>即时下载</strong>。
            </>
          )}
        </span>
      </div>
    );
  }

  // Default: prominent banner
  return (
    <div
      role="note"
      className={cn(
        'flex items-start gap-2.5 px-4 py-3 rounded-xl border text-xs md:text-sm leading-relaxed',
        meta.isUrgent
          ? 'bg-orange-50 border-orange-200 text-orange-900 dark:bg-orange-950/30 dark:border-orange-800/70 dark:text-orange-200'
          : 'bg-amber-50/90 border-amber-200/90 text-amber-900 dark:bg-amber-950/25 dark:border-amber-800/60 dark:text-amber-200',
        className
      )}
    >
      <div className="mt-0.5 flex-shrink-0 p-1 rounded-md bg-amber-100/90 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300">
        {meta.isUrgent ? <AlertTriangle size={15} /> : <Download size={15} />}
      </div>
      <div className="flex-1 min-w-0">
        <span className="font-semibold">云端存储提醒：</span>
        课件、上传讲义、素材及导出文件在云端仅保存<strong>{durationText}</strong>，
        <strong>{meta.retentionDays} 天后系统将自动删除</strong>且无法恢复。请老师在制作完成后<strong>即时下载</strong>到本地留存。
        {meta.remainingDays !== null && (
          <span className="ml-1.5 font-medium underline underline-offset-2">
            {meta.isExpired
              ? '（当前课件即将自动清理）'
              : `（当前课件剩余约 ${meta.remainingDays} 天，预计 ${meta.expiresDateText} 清理）`}
          </span>
        )}
      </div>
    </div>
  );
};
