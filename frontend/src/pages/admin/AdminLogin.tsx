import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Shield, Lock, User, ArrowLeft } from 'lucide-react';
import { adminLogin } from '@/api/platform';
import { useAuthStore } from '@/store/useAuthStore';
import { BrandLockup, Button } from '@/components/shared';

export const AdminLogin: React.FC = () => {
  const navigate = useNavigate();
  const { admin, adminChecked, refreshAdmin, setAdminSession, bootstrapLoaded, loadBootstrap } = useAuthStore();

  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!bootstrapLoaded) loadBootstrap();
    if (!adminChecked) refreshAdmin();
  }, [bootstrapLoaded, adminChecked, loadBootstrap, refreshAdmin]);

  useEffect(() => {
    if (adminChecked && admin) {
      navigate('/admin', { replace: true });
    }
  }, [adminChecked, admin, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await adminLogin(username.trim(), password);
      if (res.data?.admin) {
        setAdminSession(res.data.admin);
        navigate('/admin', { replace: true });
      }
    } catch (err: any) {
      setError(err?.response?.data?.error?.message || '管理员登录失败，请核对账号与密码');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen editorial-hero-bg flex flex-col">
      <div className="max-w-5xl w-full mx-auto px-6 py-5 flex items-center justify-between">
        <BrandLockup compact onClick={() => navigate('/')} />
        <Button variant="ghost" size="sm" onClick={() => navigate('/auth')} icon={<ArrowLeft size={15} />}>
          返回教师端
        </Button>
      </div>

      <div className="flex-1 flex items-center justify-center px-4 py-10">
        <div className="w-full max-w-md rounded-3xl bg-background-elevated border border-border-primary shadow-warm-lg p-8 space-y-6">
          <div className="text-center space-y-2">
            <div className="w-12 h-12 rounded-2xl bg-brand-pale border border-brand-border text-brand-600 flex items-center justify-center mx-auto">
              <Shield size={24} />
            </div>
            <h1 className="text-xl font-bold text-foreground-primary">平台管理后台</h1>
            <p className="text-xs text-foreground-secondary">
              全 SQL 实时热配置 · 教师授权管理 · 阿里云短信 · AI 引擎维护
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-foreground-primary mb-1.5">管理员账号</label>
              <div className="relative">
                <User
                  size={15}
                  className="absolute left-3.5 top-1/2 -translate-y-1/2 text-foreground-tertiary pointer-events-none"
                />
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full h-11 pl-10 pr-4 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400"
                  required
                  autoFocus
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-foreground-primary mb-1.5">密码</label>
              <div className="relative">
                <Lock
                  size={15}
                  className="absolute left-3.5 top-1/2 -translate-y-1/2 text-foreground-tertiary pointer-events-none"
                />
                <input
                  type="password"
                  placeholder="请输入管理员密码"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full h-11 pl-10 pr-4 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400"
                  required
                />
              </div>
            </div>

            {error && (
              <div className="text-xs px-3.5 py-2.5 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 text-red-600 dark:text-red-300">
                {error}
              </div>
            )}

            <Button type="submit" size="lg" className="w-full" loading={loading}>
              进入管理后台
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
};
