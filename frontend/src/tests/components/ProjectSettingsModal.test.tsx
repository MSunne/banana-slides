import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { ProjectSettingsModal } from '@/components/shared/ProjectSettingsModal';

const getSettings = vi.fn();
const updateSettings = vi.fn();
const resetSettings = vi.fn();

vi.mock('@/api/endpoints', () => ({
  getSettings: () => getSettings(),
  updateSettings: (...args: unknown[]) => updateSettings(...args),
  resetSettings: () => resetSettings(),
}));

vi.mock('@/components/shared', async () => {
  const actual = await vi.importActual<typeof import('@/components/shared')>('@/components/shared');
  return {
    ...actual,
    TextStyleSelector: ({ value, onChange }: { value: string; onChange: (val: string) => void }) => (
      <textarea
        data-testid="mock-style-selector"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    ),
  };
});

describe('ProjectSettingsModal (teacher workspace)', () => {
  const renderModal = (overrides: Partial<React.ComponentProps<typeof ProjectSettingsModal>> = {}) =>
    render(
      <ProjectSettingsModal
        isOpen={true}
        onClose={vi.fn()}
        extraRequirements="保持板书清晰"
        templateStyle="简约课堂风"
        onExtraRequirementsChange={vi.fn()}
        onTemplateStyleChange={vi.fn()}
        onSaveExtraRequirements={vi.fn()}
        onSaveTemplateStyle={vi.fn()}
        isSavingRequirements={false}
        isSavingTemplateStyle={false}
        {...overrides}
      />
    );

  it('hides both global settings and export settings from teachers', async () => {
    renderModal();

    expect(screen.getByRole('heading', { name: /项目级配置|Project-level Configuration/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /画面比例|Aspect Ratio/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /额外要求|Extra Requirements/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /风格描述|Style Description/ })).toBeInTheDocument();

    // Global settings are admin-only
    expect(screen.queryByRole('button', { name: /全局设置|Global Settings/ })).toBeNull();
    expect(screen.queryByText(/默认 API 配置|Default API Configuration/)).toBeNull();
    expect(screen.queryByText(/API Base URL/)).toBeNull();
    expect(screen.queryByText(/文本大模型|Text Model/)).toBeNull();

    // Export settings are admin-only and must never appear for teachers
    expect(screen.queryByRole('button', { name: /导出设置|Export Settings/ })).toBeNull();
    expect(screen.queryByText(/可编辑 PPTX 导出设置|Editable PPTX Export Settings/)).toBeNull();
    expect(screen.queryByText(/组件提取方法|Component Extraction Method/)).toBeNull();
    expect(screen.queryByText(/背景图获取方法|Background Image Method/)).toBeNull();
    expect(screen.queryByText(/图标透明背景|Icon Transparent Background/)).toBeNull();
    expect(screen.queryByText(/允许返回半成品|Allow Partial Results/)).toBeNull();
    expect(screen.queryByRole('button', { name: /保存导出设置|Save Export Settings/ })).toBeNull();

    expect(getSettings).not.toHaveBeenCalled();
    expect(updateSettings).not.toHaveBeenCalled();
    expect(resetSettings).not.toHaveBeenCalled();
  });

  it('allows teachers to save project-level settings', async () => {
    const onSaveExtraRequirements = vi.fn();
    const onSaveTemplateStyle = vi.fn();
    renderModal({ onSaveExtraRequirements, onSaveTemplateStyle });

    await userEvent.click(screen.getByRole('button', { name: /保存额外要求|Save Extra Requirements/ }));
    expect(onSaveExtraRequirements).toHaveBeenCalledTimes(1);

    await userEvent.click(screen.getByRole('button', { name: /保存风格描述|Save Style Description/ }));
    expect(onSaveTemplateStyle).toHaveBeenCalledTimes(1);
    expect(getSettings).not.toHaveBeenCalled();
  });
});
