import React from 'react';
import { Link } from 'react-router-dom';
import { useAuthStore } from '@/store/useAuthStore';

export const Footer: React.FC = () => {
  const currentYear = new Date().getFullYear();
  const bootstrap = useAuthStore((s) => s.bootstrap);
  const copyright = bootstrap?.footer_copyright || '理想学 · 教师免费备课平台';
  const icp = bootstrap?.icp_number || '';
  const contact = bootstrap?.contact_info || '';

  return (
    <footer className="relative w-full py-7 px-4 mt-auto border-t border-border-secondary/80">
      <div className="max-w-6xl mx-auto">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-foreground-tertiary">
          <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2">
            <span>© {currentYear} {copyright}</span>
            {icp && (
              <>
                <span className="text-border-hover">·</span>
                <span>{icp}</span>
              </>
            )}
            {contact && (
              <>
                <span className="text-border-hover">·</span>
                <span>{contact}</span>
              </>
            )}
          </div>

          <div className="flex items-center gap-4">
            <Link to="/legal/terms" className="hover:text-brand-600 transition-colors">
              用户服务协议
            </Link>
            <span className="text-border-hover">·</span>
            <Link to="/legal/privacy" className="hover:text-brand-600 transition-colors">
              个人信息与隐私保护政策
            </Link>
          </div>
        </div>
      </div>
    </footer>
  );
};
