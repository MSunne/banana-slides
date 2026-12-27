import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { emitQuotaExceeded } from '@/api/client';
import { QuotaExceededModal } from '@/components/shared/QuotaExceededModal';
import { useAuthStore } from '@/store/useAuthStore';

describe('QuotaExceededModal', () => {
  beforeEach(() => {
    useAuthStore.setState({
      bootstrap: {
        brand_name: '理想学 · 教师备课',
        brand_subtitle: '把时间还给课堂',
        brand_tagline: '备课工作台',
        brand_logo_url: null,
        footer_copyright: '理想学',
        icp_number: '',
        contact_info: '微信号：lxx_teacher_help',
        allow_registration: true,
        sms_enabled: false,
        auth_mode: 'password_only',
        teacher_auto_approve: true,
        require_invite_code: false,
        terms_version: '2026-01',
        preset_avatars: [],
      },
      quota: {
        usage_date: '2026-12-27',
        today_projects: 3,
        daily_project_limit: 3,
        today_images: 10,
        daily_image_limit: 80,
        total_projects: 3,
        total_project_limit: 0,
      },
      refreshTeacher: vi.fn().mockResolvedValue(null),
    });
  });

  it('opens with contact prompt and usage summary when quota exceeded event fires', async () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<QuotaExceededModal />} />
          <Route path="/history" element={<div>我的课件列表</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.queryByText('今日制作 PPT 额度已用完')).toBeNull();

    act(() => {
      emitQuotaExceeded({
        action_type: 'project_create',
        message: '您今日制作 PPT 课件已超出每日限额（3 份），如需继续制作或提升额度，请与我们联系（微信号：lxx_teacher_help），或明天再继续使用。',
        contact_info: '微信号：lxx_teacher_help',
        quota: {
          today_projects: 3,
          daily_project_limit: 3,
        },
      });
    });

    expect(await screen.findByText('今日制作 PPT 额度已用完')).toBeInTheDocument();
    expect(screen.getByText(/您今日制作 PPT 课件已超出每日限额（3 份）/)).toBeInTheDocument();
    expect(screen.getByText(/需要提升每日制作额度？请与我们联系/)).toBeInTheDocument();
    expect(screen.getByText(/今日已制作：3 \/ 3 份 PPT 课件/)).toBeInTheDocument();
    expect(screen.getByTestId('quota-contact-info')).toHaveTextContent('微信号：lxx_teacher_help');

    await userEvent.click(screen.getByRole('button', { name: /查看我的课件/ }));
    expect(await screen.findByText('我的课件列表')).toBeInTheDocument();
  });

  it('shows fallback contact guidance when platform contact_info is not configured', async () => {
    useAuthStore.setState({
      bootstrap: {
        ...useAuthStore.getState().bootstrap!,
        contact_info: '',
      },
    });

    render(
      <MemoryRouter>
        <QuotaExceededModal />
      </MemoryRouter>
    );

    act(() => {
      emitQuotaExceeded({
        action_type: 'project_create',
        message: '您今日制作 PPT 课件已超出每日限额（3 份），如需继续制作或提升额度，请与我们联系。',
        quota: { today_projects: 3, daily_project_limit: 3 },
      });
    });

    expect(await screen.findByText('今日制作 PPT 额度已用完')).toBeInTheDocument();
    expect(screen.getByText(/需要提升每日制作额度？请与我们联系/)).toBeInTheDocument();
    expect(screen.getByText(/请联系您的平台管理员或教研支持团队|请通过学校教研负责人或平台管理员与我们联系/)).toBeInTheDocument();
  });
});
