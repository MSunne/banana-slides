import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AdminExportPanel } from '@/pages/admin/AdminExportPanel';

const mockGetAdminPlatformSettings = vi.fn();
const mockUpdateAdminPlatformSettings = vi.fn();

vi.mock('@/api/platform', () => ({
  getAdminPlatformSettings: () => mockGetAdminPlatformSettings(),
  updateAdminPlatformSettings: (...args: unknown[]) => mockUpdateAdminPlatformSettings(...args),
}));

describe('AdminExportPanel', () => {
  beforeEach(() => {
    mockGetAdminPlatformSettings.mockReset();
    mockUpdateAdminPlatformSettings.mockReset();
  });

  it('loads global export settings and allows admin to save updated values for all teachers', async () => {
    mockGetAdminPlatformSettings.mockResolvedValue({
      success: true,
      data: {
        export_extractor_method: 'hybrid',
        export_inpaint_method: 'hybrid',
        enable_icon_subject_extraction: true,
        export_allow_partial: false,
      },
    });
    mockUpdateAdminPlatformSettings.mockResolvedValue({
      success: true,
      data: {
        export_extractor_method: 'mineru',
        export_inpaint_method: 'baidu',
        enable_icon_subject_extraction: false,
        export_allow_partial: true,
      },
    });

    const onNotify = vi.fn();
    render(<AdminExportPanel onNotify={onNotify} />);

    expect(await screen.findByText(/全局导出设置/)).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: /混合提取/ })).toBeChecked();
    expect(screen.getByRole('radio', { name: /混合方式获取/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /启用图标透明背景/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /允许返回半成品/ })).not.toBeChecked();

    await userEvent.click(screen.getByRole('radio', { name: /MinerU 提取/ }));
    await userEvent.click(screen.getByRole('radio', { name: /百度抹除服务获取/ }));
    await userEvent.click(screen.getByRole('checkbox', { name: /启用图标透明背景/ }));
    await userEvent.click(screen.getByRole('checkbox', { name: /允许返回半成品/ }));

    await userEvent.click(screen.getByRole('button', { name: /保存全局导出设置/ }));

    await waitFor(() => {
      expect(mockUpdateAdminPlatformSettings).toHaveBeenCalledWith({
        export_extractor_method: 'mineru',
        export_inpaint_method: 'baidu',
        enable_icon_subject_extraction: false,
        export_allow_partial: true,
      });
    });
    expect(onNotify).toHaveBeenCalledWith(expect.stringContaining('全局导出设置已保存'), 'success');
  });
});
