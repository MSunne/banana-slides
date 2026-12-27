import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertCircle, BookOpen, Check, Copy, MessageCircle } from 'lucide-react';
import { QUOTA_EXCEEDED_EVENT, type QuotaExceededDetail } from '@/api/client';
import { useAuthStore } from '@/store/useAuthStore';
import { Modal } from './Modal';
import { Button } from './Button';

export const QuotaExceededModal: React.FC = () => {
  const navigate = useNavigate();
  const { bootstrap, quota: storeQuota, refreshTeacher } = useAuthStore();
  const [detail, setDetail] = useState<QuotaExceededDetail | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const handler = (evt: Event) => {
      const payload = (evt as CustomEvent<QuotaExceededDetail>).detail;
      if (!payload) return;
      setCopied(false);
      setDetail(payload);
      refreshTeacher();
    };
    window.addEventListener(QUOTA_EXCEEDED_EVENT, handler);
    return () => window.removeEventListener(QUOTA_EXCEEDED_EVENT, handler);
  }, [refreshTeacher]);

  const effectiveQuota = detail?.quota || storeQuota || undefined;
  const contactInfo = (detail?.contact_info || bootstrap?.contact_info || '').trim();
  const isImageLimit = detail?.action_type === 'image_generate';
  const isTotalLimit =
    detail?.action_type === 'project_create' &&
    effectiveQuota &&
    (effectiveQuota.total_project_limit ?? 0) > 0 &&
    (effectiveQuota.total_projects ?? 0) >= (effectiveQuota.total_project_limit ?? 0) &&
    ((effectiveQuota.daily_project_limit ?? 0) <= 0 ||
      (effectiveQuota.today_projects ?? 0) < (effectiveQuota.daily_project_limit ?? 0));

  const modalTitle = isImageLimit
    ? '今日课件版面生成额度已用完'
    : isTotalLimit
      ? '课件保存数量已达上限'
      : '今日制作 PPT 额度已用完';

  const handleCopyContact = async () => {
    if (!contactInfo) return;
    try {
      await navigator.clipboard.writeText(contactInfo);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // ignore clipboard fallback failure
    }
  };

  const handleClose = () => {
    setDetail(null);
  };

  const handleGoHistory = () => {
    setDetail(null);
    navigate('/history');
  };

  return (
    <Modal isOpen={Boolean(detail)} onClose={handleClose} title={modalTitle} size="sm">
      {detail && (
        <div className="space-y-4">
          <div className="flex items-start gap-3 p-4 rounded-2xl bg-brand-pale/80 border border-brand-border">
            <AlertCircle size={20} className="text-brand-600 flex-shrink-0 mt-0.5" />
            <div className="space-y-1.5 text-sm leading-relaxed text-foreground-primary">
              <p className="font-medium">{detail.message}</p>
              {!isImageLimit && effectiveQuota && (effectiveQuota.daily_project_limit ?? 0) > 0 && !isTotalLimit && (
                <p className="text-xs text-foreground-secondary">
                  今日已制作：{effectiveQuota.today_projects ?? 0} / {effectiveQuota.daily_project_limit} 份 PPT 课件
                </p>
              )}
              {isImageLimit && effectiveQuota && (effectiveQuota.daily_image_limit ?? 0) > 0 && (
                <p className="text-xs text-foreground-secondary">
                  今日已生成版面：{effectiveQuota.today_images ?? 0} / {effectiveQuota.daily_image_limit} 页
                </p>
              )}
            </div>
          </div>

          <div className="p-4 rounded-2xl bg-background-secondary/80 border border-border-primary space-y-2.5">
            <div className="flex items-center gap-2 text-xs font-semibold text-foreground-primary">
              <MessageCircle size={15} className="text-brand-500" />
              <span>需要提升每日制作额度？请与我们联系</span>
            </div>
            {contactInfo ? (
              <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-background-elevated border border-border-primary">
                <span className="text-sm font-medium text-brand-ink break-all" data-testid="quota-contact-info">
                  {contactInfo}
                </span>
                <button
                  type="button"
                  onClick={handleCopyContact}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium bg-brand-pale text-brand-ink hover:bg-brand-100 transition-colors flex-shrink-0"
                >
                  {copied ? <Check size={13} /> : <Copy size={13} />}
                  <span>{copied ? '已复制' : '复制'}</span>
                </button>
              </div>
            ) : (
              <p className="text-xs text-foreground-secondary leading-relaxed">
                请通过学校教研负责人或平台管理员与我们联系申请提升您的每日制作额度；您也可以明天继续免费使用，或先编辑已创建的课件。
              </p>
            )}
          </div>

          <div className="flex items-center justify-end gap-2 pt-1">
            <Button variant="ghost" size="sm" onClick={handleGoHistory} icon={<BookOpen size={14} />}>
              查看我的课件
            </Button>
            <Button size="sm" onClick={handleClose}>
              我知道了
            </Button>
          </div>
        </div>
      )}
    </Modal>
  );
};
