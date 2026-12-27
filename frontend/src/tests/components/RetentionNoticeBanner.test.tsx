import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import { RetentionNoticeBanner, computeRetentionMeta } from '@/components/shared/RetentionNoticeBanner';
import { useAuthStore } from '@/store/useAuthStore';

describe('RetentionNoticeBanner', () => {
  beforeEach(() => {
    useAuthStore.setState({
      bootstrap: {
        brand_name: '理想学 · 教师备课',
        brand_subtitle: '把时间还给课堂',
        brand_tagline: '备课工作台',
        brand_logo_url: null,
        footer_copyright: '理想学',
        icp_number: '',
        contact_info: '',
        allow_registration: true,
        sms_enabled: false,
        auth_mode: 'password_only',
        teacher_auto_approve: true,
        require_invite_code: false,
        terms_version: '2026-01',
        file_retention_days: 14,
        direct_upload_enabled: true,
        preset_avatars: [],
      },
    });
  });

  it('renders clear 14-day (two-week) reminder in banner mode', () => {
    render(<RetentionNoticeBanner variant="banner" />);
    expect(screen.getByText(/两周（14 天）/)).toBeInTheDocument();
    expect(screen.getByText(/14 天后系统将自动删除/)).toBeInTheDocument();
    expect(screen.getByText(/即时下载/)).toBeInTheDocument();
  });

  it('shows remaining days countdown in inline mode', () => {
    const expiresAt = new Date(Date.now() + 10 * 24 * 60 * 60 * 1000).toISOString();
    render(<RetentionNoticeBanner variant="inline" expiresAt={expiresAt} />);
    expect(screen.getByText(/本课件云端仅保存/)).toBeInTheDocument();
    expect(screen.getByText(/剩余约 10 天/)).toBeInTheDocument();
    expect(screen.getByText(/即时下载/)).toBeInTheDocument();
  });

  it('marks items with <= 3 remaining days as urgent and shows expiry badge', () => {
    const now = Date.parse('2026-12-27T10:00:00Z');
    const twoDaysLeft = new Date(now + 2 * 24 * 60 * 60 * 1000).toISOString();
    const meta = computeRetentionMeta({ expiresAt: twoDaysLeft, now });
    expect(meta.remainingDays).toBe(2);
    expect(meta.isUrgent).toBe(true);
    expect(meta.isExpired).toBe(false);

    render(<RetentionNoticeBanner variant="badge" expiresAt={new Date(Date.now() + 2 * 24 * 60 * 60 * 1000).toISOString()} />);
    expect(screen.getByText('剩余 2 天到期')).toBeInTheDocument();
  });

  it('reflects custom retention days from bootstrap settings', () => {
    useAuthStore.setState({
      bootstrap: {
        ...useAuthStore.getState().bootstrap!,
        file_retention_days: 7,
      },
    });
    render(<RetentionNoticeBanner variant="banner" />);
    expect(screen.getByText(/7 天后系统将自动删除/)).toBeInTheDocument();
  });
});
