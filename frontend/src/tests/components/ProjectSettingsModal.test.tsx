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
        onSaveExportSettings={vi.fn()}
        {...overrides}
      />
    );

  it('hides global settings tab and never exposes global API or model config to teachers', async () => {
    renderModal();

    expect(screen.getByRole('button', { name: /项目设置|Project Settings/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /导出设置|Export Settings/ })).toBeInTheDocument();

    expect(screen.queryByRole('button', { name: /全局设置|Global Settings/ })).toBeNull();
    expect(screen.queryByText(/默认 API 配置|Default API Configuration/)).toBeNull();
    expect(screen.queryByText(/API Base URL/)).toBeNull();
    expect(screen.queryByText(/文本大模型|Text Model/)).toBeNull();

    expect(getSettings).not.toHaveBeenCalled();
    expect(updateSettings).not.toHaveBeenCalled();
    expect(resetSettings).not.toHaveBeenCalled();
  });

  it('still allows teachers to switch between project and export tabs', async () => {
    const onSaveExportSettings = vi.fn();
    renderModal({ onSaveExportSettings });

    await userEvent.click(screen.getByRole('button', { name: /导出设置|Export Settings/ }));
    expect(screen.getByText(/可编辑 PPTX 导出设置|Editable PPTX Export Settings/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /保存导出设置|Save Export Settings/ }));
    expect(onSaveExportSettings).toHaveBeenCalledTimes(1);
    expect(getSettings).not.toHaveBeenCalled();
  });
});
