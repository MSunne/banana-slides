import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, ShieldCheck, FileText } from 'lucide-react';
import { getPublicLegal, type LegalDocuments } from '@/api/platform';
import { BrandLockup, Button, Footer, Markdown } from '@/components/shared';
import { cn } from '@/utils';

interface LegalPageProps {
  initialTab: 'terms' | 'privacy';
}

export const LegalPage: React.FC<LegalPageProps> = ({ initialTab }) => {
  const navigate = useNavigate();
  const [tab, setTab] = useState<'terms' | 'privacy'>(initialTab);
  const [docs, setDocs] = useState<LegalDocuments | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await getPublicLegal();
        if (active && res.data) setDocs(res.data);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="min-h-screen editorial-hero-bg flex flex-col">
      <header className="sticky top-0 z-30 h-16 bg-background-primary/90 backdrop-blur-xl border-b border-border-primary/80">
        <div className="max-w-4xl mx-auto px-5 h-full flex items-center justify-between">
          <BrandLockup compact onClick={() => navigate('/')} />
          <Button variant="ghost" size="sm" onClick={() => navigate(-1)} icon={<ArrowLeft size={15} />}>
            返回
          </Button>
        </div>
      </header>

      <main className="flex-1 w-full max-w-4xl mx-auto px-5 py-8 md:py-12">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
          <div className="inline-flex p-1 rounded-full bg-background-secondary border border-border-primary">
            <button
              type="button"
              onClick={() => {
                setTab('terms');
                navigate('/legal/terms', { replace: true });
              }}
              className={cn(
                'inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full text-sm font-medium transition-all',
                tab === 'terms'
                  ? 'bg-background-elevated text-brand-600 shadow-sm'
                  : 'text-foreground-secondary hover:text-foreground-primary'
              )}
            >
              <FileText size={14} />
              用户服务协议
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('privacy');
                navigate('/legal/privacy', { replace: true });
              }}
              className={cn(
                'inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full text-sm font-medium transition-all',
                tab === 'privacy'
                  ? 'bg-background-elevated text-brand-600 shadow-sm'
                  : 'text-foreground-secondary hover:text-foreground-primary'
              )}
            >
              <ShieldCheck size={14} />
              个人信息与隐私保护政策
            </button>
          </div>
          {docs?.version && (
            <span className="text-xs text-foreground-tertiary">协议版本：{docs.version}</span>
          )}
        </div>

        <article className="rounded-3xl bg-background-elevated border border-border-primary shadow-warm p-6 sm:p-10">
          {loading ? (
            <div className="py-16 text-center text-sm text-foreground-secondary">正在载入协议全文...</div>
          ) : (
            <div className="prose prose-sm sm:prose-base max-w-none text-foreground-primary">
              <Markdown>{tab === 'privacy' ? docs?.privacy_content || '' : docs?.terms_content || ''}</Markdown>
            </div>
          )}
        </article>
      </main>

      <Footer />
    </div>
  );
};
