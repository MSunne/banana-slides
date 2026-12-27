import React, { useState } from 'react';
import { BookOpen, Layers, SlidersHorizontal, Download, ChevronLeft, ChevronRight, CheckCircle2 } from 'lucide-react';
import { Modal } from './Modal';
import { Button } from './Button';

interface HelpModalProps {
  isOpen: boolean;
  onClose: () => void;
}

const GUIDE_STEPS = [
  {
    num: '01',
    title: '四种备课起步方式',
    subtitle: '无论手头只有课题想法，还是已有完整教案与往年旧课件，都能直接开始',
    icon: <BookOpen size={20} className="text-brand-600" />,
    items: [
      {
        head: '按课题备课',
        body: '输入课题名称、授课年级与教学目标，系统自动梳理导入、新授、例题与课堂小结的完整脉络。',
      },
      {
        head: '按教案生成',
        body: '直接粘贴已写好的备课提纲或上传 Word / PDF 讲义，自动切分为结构清晰的分页大纲。',
      },
      {
        head: '按逐页脚本',
        body: '如已确定每页讲什么、配什么图，可直接按逐页内容直接进入版面生成。',
      },
      {
        head: '旧课件翻新',
        body: '上传往年沉淀的 PDF 或 PPTX 课件，保留原有知识重点，一键统一清爽的课堂视觉版式。',
      },
    ],
  },
  {
    num: '02',
    title: '按教学节奏随时微调',
    subtitle: '课件始终由老师掌控，重点难点可逐页增删、局部修改',
    icon: <SlidersHorizontal size={20} className="text-brand-600" />,
    items: [
      {
        head: '结构化大纲拖拽调整',
        body: '自由增删页面、调整讲解顺序，也可以直接用自然语言说明“增加一页易错题对比”或“精简概念引入”。',
      },
      {
        head: '统一或分页板书风格',
        body: '支持选用清爽教学风、学术期刊风等预设板书风格，也可以上传本校模板图作为整套课件的视觉参考。',
      },
      {
        head: '局部定向修改与历史回溯',
        body: '某页公式、图表或文字想调整时，可直接圈选局部说明修改意见，所有历史版本均保留随时可恢复。',
      },
    ],
  },
  {
    num: '03',
    title: '直接走上讲台的多格式导出',
    subtitle: '导出文件兼容教室多媒体电脑的 PowerPoint 与 WPS，也可制作微课视频',
    icon: <Download size={20} className="text-brand-600" />,
    items: [
      {
        head: '标准 PPTX / 可编辑 PPTX',
        body: '既可快速导出高保真演示 PPTX，也支持文字可编辑模式，方便课前在教室电脑上临场微调字句。',
      },
      {
        head: '课堂讲义 PDF 与高清图片',
        body: '一键导出打印版 PDF 讲义或分页高清图，便于发到班级群供学生课前预习与课后复习。',
      },
      {
        head: '带旁白与字幕的微课视频',
        body: '为每页自动整理口语化讲课稿并合成自然语音，快速导出带滚动字幕的 MP4 微课视频。',
      },
    ],
  },
];

export const HelpModal: React.FC<HelpModalProps> = ({ isOpen, onClose }) => {
  const [stepIdx, setStepIdx] = useState(0);
  const current = GUIDE_STEPS[stepIdx];

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="" size="lg">
      <div className="space-y-6">
        <div className="text-center pb-4 border-b border-border-secondary">
          <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-brand-pale border border-brand-border text-brand-ink text-xs font-medium mb-3">
            <Layers size={14} />
            <span>教师备课上手指南 · {current.num} / 03</span>
          </div>
          <h2 className="text-xl font-bold text-foreground-primary">{current.title}</h2>
          <p className="text-sm text-foreground-secondary mt-1">{current.subtitle}</p>
        </div>

        <div className="flex justify-center gap-2">
          {GUIDE_STEPS.map((s, idx) => (
            <button
              key={s.num}
              type="button"
              onClick={() => setStepIdx(idx)}
              className={`h-2 rounded-full transition-all ${
                idx === stepIdx ? 'w-8 bg-brand-500' : 'w-2 bg-border-hover hover:bg-brand-300'
              }`}
              title={s.title}
            />
          ))}
        </div>

        <div className="space-y-2.5">
          {current.items.map((item) => (
            <div
              key={item.head}
              className="flex gap-3 p-3.5 rounded-2xl bg-background-secondary/70 border border-border-primary"
            >
              <CheckCircle2 size={17} className="text-brand-500 flex-shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <h4 className="text-sm font-semibold text-foreground-primary">{item.head}</h4>
                <p className="text-xs sm:text-sm text-foreground-secondary leading-relaxed">{item.body}</p>
              </div>
            </div>
          ))}
        </div>

        <div className="pt-3 pb-1 border-t border-border-secondary flex items-center justify-between">
          <div>
            {stepIdx > 0 && (
              <Button variant="ghost" size="sm" onClick={() => setStepIdx(stepIdx - 1)} icon={<ChevronLeft size={16} />}>
                上一页
              </Button>
            )}
          </div>
          <div>
            {stepIdx < GUIDE_STEPS.length - 1 ? (
              <Button size="sm" onClick={() => setStepIdx(stepIdx + 1)}>
                下一页 <ChevronRight size={16} className="ml-1" />
              </Button>
            ) : (
              <Button size="sm" onClick={onClose}>
                开始备课
              </Button>
            )}
          </div>
        </div>
      </div>
    </Modal>
  );
};
