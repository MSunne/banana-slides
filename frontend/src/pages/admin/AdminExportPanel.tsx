import React, { useEffect, useState } from 'react';
import { Save, Sparkles, AlertTriangle, Download } from 'lucide-react';
import {
  getAdminPlatformSettings,
  updateAdminPlatformSettings,
} from '@/api/platform';
import { Button } from '@/components/shared';
import type { ExportExtractorMethod, ExportInpaintMethod } from '@/types';

interface AdminExportPanelProps {
  onNotify: (msg: string, type?: 'success' | 'error') => void;
}

const EXTRACTOR_METHOD_OPTIONS: Array<{
  value: ExportExtractorMethod;
  label: string;
  desc: string;
}> = [
  {
    value: 'hybrid',
    label: '混合提取（推荐）',
    desc: 'MinerU 版面分析 + 百度高精度 OCR，文字识别更精确',
  },
  {
    value: 'mineru',
    label: 'MinerU 提取',
    desc: '仅使用 MinerU 进行版面分析和文字识别',
  },
];

const INPAINT_METHOD_OPTIONS: Array<{
  value: ExportInpaintMethod;
  label: string;
  desc: string;
  usesAI: boolean;
}> = [
  {
    value: 'hybrid',
    label: '混合方式获取（推荐）',
    desc: '百度精确去除文字 + 生成式模型提升画质',
    usesAI: true,
  },
  {
    value: 'generative',
    label: '生成式获取',
    desc: '使用生成式大模型（如 Gemini）直接生成背景，背景质量高但有遗留元素的可能',
    usesAI: true,
  },
  {
    value: 'baidu',
    label: '百度抹除服务获取',
    desc: '使用百度图像修复 API，速度快但画质一般',
    usesAI: false,
  },
];

export const AdminExportPanel: React.FC<AdminExportPanelProps> = ({ onNotify }) => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [extractorMethod, setExtractorMethod] = useState<ExportExtractorMethod>('hybrid');
  const [inpaintMethod, setInpaintMethod] = useState<ExportInpaintMethod>('hybrid');
  const [enableIconSubjectExtraction, setEnableIconSubjectExtraction] = useState<boolean>(true);
  const [exportAllowPartial, setExportAllowPartial] = useState<boolean>(false);

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      setLoading(true);
      try {
        const res = await getAdminPlatformSettings();
        if (!mounted || !res.data) return;
        setExtractorMethod(res.data.export_extractor_method || 'hybrid');
        setInpaintMethod(res.data.export_inpaint_method || 'hybrid');
        setEnableIconSubjectExtraction(res.data.enable_icon_subject_extraction ?? true);
        setExportAllowPartial(Boolean(res.data.export_allow_partial));
      } catch (err: any) {
        if (mounted) {
          onNotify(err?.response?.data?.error?.message || '加载全局导出设置失败', 'error');
        }
      } finally {
        if (mounted) setLoading(false);
      }
    };
    load();
    return () => {
      mounted = false;
    };
  }, [onNotify]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await updateAdminPlatformSettings({
        export_extractor_method: extractorMethod,
        export_inpaint_method: inpaintMethod,
        enable_icon_subject_extraction: enableIconSubjectExtraction,
        export_allow_partial: exportAllowPartial,
      });
      if (res.data) {
        setExtractorMethod(res.data.export_extractor_method || 'hybrid');
        setInpaintMethod(res.data.export_inpaint_method || 'hybrid');
        setEnableIconSubjectExtraction(res.data.enable_icon_subject_extraction ?? true);
        setExportAllowPartial(Boolean(res.data.export_allow_partial));
      }
      onNotify('全局导出设置已保存至 SQL，对全站所有教师实时生效', 'success');
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '保存全局导出设置失败', 'error');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <div className="py-12 text-center text-sm text-foreground-secondary">加载全局导出设置...</div>;
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <div className="flex items-center gap-2">
          <Download size={20} className="text-brand-500" />
          <h2 className="text-xl font-bold text-foreground-primary">全局导出设置（仅管理员配置 · 对全站生效）</h2>
        </div>
        <p className="text-xs text-foreground-secondary mt-1">
          配置全站统一的「导出可编辑 PPTX」与「导出讲解视频」处理策略。保存至 SQL 后立即对所有教师和课件生效，无需重启服务；教师工作台不再展示导出设置项。
        </p>
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        {/* 组件提取方法 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4 shadow-warm">
          <div>
            <h3 className="text-sm font-semibold text-foreground-primary">组件提取方法</h3>
            <p className="text-xs text-foreground-tertiary mt-1">
              选择如何从 PPT 图片中提取文字、表格等可编辑组件
            </p>
          </div>
          <div className="space-y-3">
            {EXTRACTOR_METHOD_OPTIONS.map((option) => (
              <label
                key={option.value}
                className={`flex items-start gap-3 p-4 rounded-xl border-2 cursor-pointer transition-all ${
                  extractorMethod === option.value
                    ? 'border-brand-500 bg-brand-pale/60 dark:bg-background-secondary'
                    : 'border-border-primary hover:border-brand-border bg-background-primary/40 dark:bg-background-secondary'
                }`}
              >
                <input
                  type="radio"
                  name="adminExtractorMethod"
                  value={option.value}
                  checked={extractorMethod === option.value}
                  onChange={() => setExtractorMethod(option.value)}
                  className="mt-1 w-4 h-4 accent-[#E46525]"
                />
                <div className="flex-1">
                  <div className="text-sm font-medium text-foreground-primary">{option.label}</div>
                  <div className="text-xs text-foreground-tertiary mt-1">{option.desc}</div>
                </div>
              </label>
            ))}
          </div>
        </div>

        {/* 背景图获取方法 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4 shadow-warm">
          <div>
            <h3 className="text-sm font-semibold text-foreground-primary">背景图获取方法</h3>
            <p className="text-xs text-foreground-tertiary mt-1">
              选择如何生成干净的背景图（移除原图中的文字后用于 PPT 背景）
            </p>
          </div>
          <div className="space-y-3">
            {INPAINT_METHOD_OPTIONS.map((option) => (
              <label
                key={option.value}
                className={`flex items-start gap-3 p-4 rounded-xl border-2 cursor-pointer transition-all ${
                  inpaintMethod === option.value
                    ? 'border-brand-500 bg-brand-pale/60 dark:bg-background-secondary'
                    : 'border-border-primary hover:border-brand-border bg-background-primary/40 dark:bg-background-secondary'
                }`}
              >
                <input
                  type="radio"
                  name="adminInpaintMethod"
                  value={option.value}
                  checked={inpaintMethod === option.value}
                  onChange={() => setInpaintMethod(option.value)}
                  className="mt-1 w-4 h-4 accent-[#E46525]"
                />
                <div className="flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-medium text-foreground-primary">{option.label}</span>
                    {option.usesAI && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-amber-100 dark:bg-amber-900/30 text-amber-800 dark:text-amber-300">
                        <Sparkles size={12} />
                        使用文生图模型
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-foreground-tertiary mt-1">{option.desc}</div>
                </div>
              </label>
            ))}
          </div>
          <div className="pl-4 border-l-4 border-yellow-300 dark:border-yellow-600 flex items-start gap-2">
            <AlertTriangle size={16} className="text-yellow-600 dark:text-yellow-500 flex-shrink-0 mt-0.5" />
            <p className="text-xs text-foreground-secondary">
              <strong>提示：</strong>标有「使用文生图模型」的选项会调用 AI 图片生成 API（如 Gemini），每页会产生额外的 API 调用费用。如果需要控制成本，可选择「百度抹除服务获取」方式。
            </p>
          </div>
        </div>

        {/* 图标透明背景 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4 shadow-warm">
          <div>
            <h3 className="text-sm font-semibold text-foreground-primary">图标透明背景</h3>
          </div>
          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={enableIconSubjectExtraction}
              onChange={(e) => setEnableIconSubjectExtraction(e.target.checked)}
              className="mt-1 w-4 h-4 accent-[#E46525] rounded"
            />
            <div className="flex-1">
              <div className="text-sm font-medium text-foreground-primary">启用图标透明背景</div>
              <div className="text-xs text-foreground-tertiary mt-1 leading-relaxed">
                开启后，导出时对识别为图标的图片调用本地 RMBG-2.0 模型抠图，获取透明背景 PNG 后再贴入 PPT，避免图标自带的原 PPT 背景在新底色上突兀显示。仅对识别为图标的元素生效，照片/插图保持原矩形裁剪。
              </div>
            </div>
          </label>
          <div className="pl-4 border-l-4 border-yellow-300 dark:border-yellow-600 flex items-start gap-2">
            <AlertTriangle size={16} className="text-yellow-600 dark:text-yellow-500 flex-shrink-0 mt-0.5" />
            <p className="text-xs text-foreground-secondary">
              <strong>提示：</strong>基于 RMBG-2.0 ONNX 模型本地推理，首次使用会自动下载约 512MB 模型；单张图标处理失败时会自动回退到原矩形裁剪，不影响导出。
            </p>
          </div>
        </div>

        {/* 错误处理策略 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4 shadow-warm">
          <div>
            <h3 className="text-sm font-semibold text-foreground-primary">错误处理策略</h3>
            <p className="text-xs text-foreground-tertiary mt-1">
              配置全站导出过程中遇到错误时的统一处理方式
            </p>
          </div>
          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={exportAllowPartial}
              onChange={(e) => setExportAllowPartial(e.target.checked)}
              className="mt-1 w-4 h-4 accent-red-500 rounded"
            />
            <div className="flex-1">
              <div className="text-sm font-medium text-foreground-primary">允许返回半成品</div>
              <div className="text-xs text-foreground-tertiary mt-1 leading-relaxed">
                开启后，导出过程中遇到错误（如样式提取失败、文本渲染失败等）时会跳过错误继续导出，最终可能得到不完整的结果。关闭时，任何错误都会立即停止导出并提示具体原因。
              </div>
            </div>
          </label>
          <div className="pl-4 border-l-4 border-red-300 dark:border-red-600 flex items-start gap-2">
            <AlertTriangle size={16} className="text-red-700 dark:text-red-400 flex-shrink-0 mt-0.5" />
            <p className="text-xs text-foreground-secondary">
              <strong>警告：</strong>开启此选项可能导致导出的 PPTX 文件中部分文字样式丢失、元素位置错误或内容缺失。建议仅在需要快速获取结果且可以接受质量损失时开启。
            </p>
          </div>

          <div className="flex justify-end pt-2">
            <Button type="submit" loading={saving} icon={<Save size={15} />}>
              保存全局导出设置（SQL 热生效）
            </Button>
          </div>
        </div>
      </form>
    </div>
  );
};
