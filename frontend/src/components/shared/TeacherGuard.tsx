import React, { useEffect, useState } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { Clock, AlertCircle, ShieldOff, RefreshCw, LogOut } from 'lucide-react';
import { useAuthStore } from '@/store/useAuthStore';
import { updateTeacherProfile } from '@/api/platform';
import { BrandLockup } from './BrandMark';
import { TeacherAvatar } from './TeacherAvatar';
import { Button } from './Button';
import { Input } from './Input';

export const TeacherGuard: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();
  const {
    bootstrap,
    bootstrapLoaded,
    bootstrapError,
    teacher,
    teacherChecked,
    loadBootstrap,
    refreshTeacher,
    setTeacherSession,
    signOutTeacher,
  } = useAuthStore();

  const [checking, setChecking] = useState(false);
  const [resubmitName, setResubmitName] = useState('');
  const [resubmitSchool, setResubmitSchool] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [resubmitError, setResubmitError] = useState('');

  useEffect(() => {
    if (!bootstrapLoaded) {
      loadBootstrap();
    }
    if (!teacherChecked) {
      refreshTeacher();
    }
  }, [bootstrapLoaded, teacherChecked, loadBootstrap, refreshTeacher]);

  useEffect(() => {
    if (teacher) {
      setResubmitName(teacher.name);
      setResubmitSchool(teacher.school);
    }
  }, [teacher]);

  // 响应全局鉴权失效或管理员即时撤销授权事件
  useEffect(() => {
    const onAuthEvent = (evt: Event) => {
      const detail = (evt as CustomEvent).detail || {};
      const url = String(detail.url || '');
      if (
        url.startsWith('/api/admin')
        || url.startsWith('/api/settings')
        || detail.code === 'ADMIN_UNAUTHORIZED'
      ) {
        return;
      }
      if (detail.status === 401 || detail.code?.startsWith('TEACHER_')) {
        refreshTeacher();
      }
    };
    window.addEventListener('lxx:auth-event', onAuthEvent);
    return () => window.removeEventListener('lxx:auth-event', onAuthEvent);
  }, [refreshTeacher]);

  if (!bootstrapLoaded || !teacherChecked) {
    return (
      <div className="min-h-screen editorial-hero-bg flex flex-col items-center justify-center gap-4">
        <div className="w-9 h-9 rounded-full border-2 border-brand-200 border-t-brand-500 animate-spin" />
        <p className="text-sm text-foreground-secondary">正在载入备课工作台...</p>
      </div>
    );
  }

  if (bootstrapError && !bootstrap) {
    return (
      <div className="min-h-screen editorial-hero-bg flex items-center justify-center p-6">
        <div className="w-full max-w-sm rounded-3xl bg-background-elevated border border-border-primary shadow-warm-lg p-7 text-center space-y-4">
          <p className="text-base font-semibold text-foreground-primary">暂无法连接服务</p>
          <p className="text-sm text-foreground-secondary">{bootstrapError}</p>
          <Button
            className="w-full"
            onClick={() => {
              loadBootstrap();
              refreshTeacher();
            }}
          >
            重新连接
          </Button>
        </div>
      </div>
    );
  }

  if (!teacher) {
    return <Navigate to="/auth" state={{ from: location.pathname + location.search }} replace />;
  }

  if (teacher.status === 'approved') {
    return <>{children}</>;
  }

  const handleRefreshStatus = async () => {
    setChecking(true);
    await refreshTeacher();
    setChecking(false);
  };

  const handleResubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setResubmitError('');
    try {
      const res = await updateTeacherProfile({
        name: resubmitName.trim(),
        school: resubmitSchool.trim(),
        resubmit: true,
      });
      if (res.data?.teacher) {
        setTeacherSession(res.data.teacher, res.data.quota);
      }
    } catch (err: any) {
      setResubmitError(err?.response?.data?.error?.message || '重新提交失败，请检查填写内容');
    } finally {
      setSubmitting(false);
    }
  };

  // 待审核 / 已驳回 / 已停用状态页
  return (
    <div className="min-h-screen editorial-hero-bg flex flex-col">
      <div className="max-w-5xl w-full mx-auto px-6 py-5 flex items-center justify-between">
        <BrandLockup />
        <Button variant="ghost" size="sm" onClick={signOutTeacher} icon={<LogOut size={15} />}>
          切换账号
        </Button>
      </div>

      <div className="flex-1 flex items-center justify-center px-4 py-10">
        <div className="w-full max-w-md rounded-3xl bg-background-elevated border border-border-primary shadow-warm-lg p-8 space-y-6">
          <div className="flex flex-col items-center text-center space-y-3">
            <div className="relative">
              <TeacherAvatar avatarUrl={teacher.avatar_url} name={teacher.name} size="lg" />
              <span className="absolute -bottom-1 -right-1 w-7 h-7 rounded-full bg-background-elevated border border-border-primary flex items-center justify-center shadow-sm">
                {teacher.status === 'pending' && <Clock size={15} className="text-brand-500" />}
                {teacher.status === 'rejected' && <AlertCircle size={15} className="text-red-500" />}
                {teacher.status === 'disabled' && <ShieldOff size={15} className="text-foreground-tertiary" />}
              </span>
            </div>

            {teacher.status === 'pending' && (
              <>
                <h2 className="text-xl font-bold text-foreground-primary">认证资料审核中</h2>
                <p className="text-sm text-foreground-secondary leading-relaxed">
                  {teacher.name}老师您好，您提交的认证资料（{teacher.school}）已送达管理员。审核授权通过后即可免费使用全部备课功能。
                </p>
              </>
            )}

            {teacher.status === 'rejected' && (
              <>
                <h2 className="text-xl font-bold text-foreground-primary">认证申请暂未通过</h2>
                <div className="w-full text-left text-sm px-4 py-3 rounded-2xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 text-red-700 dark:text-red-300">
                  原因：{teacher.reject_reason || '请核实您的姓名与学校信息后重新提交。'}
                </div>
              </>
            )}

            {teacher.status === 'disabled' && (
              <>
                <h2 className="text-xl font-bold text-foreground-primary">当前账号暂已停用</h2>
                <p className="text-sm text-foreground-secondary leading-relaxed">
                  您的教师使用权限已被管理员暂停。如有疑问，请联系平台管理员重新授权。
                </p>
                {bootstrap?.contact_info && (
                  <p className="text-xs text-brand-ink bg-brand-pale px-3 py-1.5 rounded-full">
                    联系方式：{bootstrap.contact_info}
                  </p>
                )}
              </>
            )}
          </div>

          {teacher.status === 'rejected' ? (
            <form onSubmit={handleResubmit} className="space-y-3 pt-2 border-t border-border-secondary">
              <Input
                label="教师姓名"
                value={resubmitName}
                onChange={(e) => setResubmitName(e.target.value)}
                required
              />
              <Input
                label="所在学校"
                value={resubmitSchool}
                onChange={(e) => setResubmitSchool(e.target.value)}
                required
              />
              {resubmitError && <p className="text-xs text-red-500">{resubmitError}</p>}
              <Button type="submit" className="w-full" loading={submitting}>
                修改并重新提交认证
              </Button>
            </form>
          ) : (
            <div className="pt-2 flex flex-col gap-2.5">
              <Button
                className="w-full"
                onClick={handleRefreshStatus}
                loading={checking}
                icon={<RefreshCw size={15} />}
              >
                刷新授权状态
              </Button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
