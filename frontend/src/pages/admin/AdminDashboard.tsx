import React, { useCallback, useEffect, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  Users,
  Cpu,
  Download,
  HardDrive,
  MessageSquare,
  Sliders,
  History,
  LogOut,
  KeyRound,
  ExternalLink,
  Clock,
  CheckCircle2,
  BookOpen,
  Image as ImageIcon,
} from 'lucide-react';
import {
  changeAdminPassword,
  getAdminDashboard,
  listAdminAuditLogs,
  type AdminAuditLogItem,
  type AdminDashboardData,
} from '@/api/platform';
import { useAuthStore } from '@/store/useAuthStore';
import { BrandLockup, Button, Input, Modal, useToast } from '@/components/shared';
import { Settings } from '@/pages/Settings';
import { AdminTeachersPanel } from './AdminTeachersPanel';
import { AdminExportPanel } from './AdminExportPanel';
import { AdminStoragePanel } from './AdminStoragePanel';
import { AdminSmsPanel } from './AdminSmsPanel';
import { AdminPlatformPanel } from './AdminPlatformPanel';
import { cn } from '@/utils';

type AdminTab = 'overview' | 'teachers' | 'ai' | 'export' | 'storage' | 'sms' | 'platform' | 'audit';

const NAV_ITEMS: Array<{ key: AdminTab; label: string; icon: React.ReactNode }> = [
  { key: 'overview', label: '运行概览', icon: <LayoutDashboard size={17} /> },
  { key: 'teachers', label: '教师管理与授权', icon: <Users size={17} /> },
  { key: 'ai', label: 'AI 模型服务配置', icon: <Cpu size={17} /> },
  { key: 'export', label: '全局导出设置', icon: <Download size={17} /> },
  { key: 'storage', label: '对象存储（七牛云）', icon: <HardDrive size={17} /> },
  { key: 'sms', label: '阿里云短信配置', icon: <MessageSquare size={17} /> },
  { key: 'platform', label: '平台与防刷设置', icon: <Sliders size={17} /> },
  { key: 'audit', label: '操作审计日志', icon: <History size={17} /> },
];

export const AdminDashboard: React.FC = () => {
  const navigate = useNavigate();
  const { show, ToastContainer } = useToast();
  const { admin, adminChecked, refreshAdmin, signOutAdmin, bootstrapLoaded, loadBootstrap } = useAuthStore();

  const [activeTab, setActiveTab] = useState<AdminTab>('overview');
  const [teacherPresetFilter, setTeacherPresetFilter] = useState<string>('all');
  const [dashboard, setDashboard] = useState<AdminDashboardData | null>(null);
  const [auditLogs, setAuditLogs] = useState<AdminAuditLogItem[]>([]);
  const [auditPage, setAuditPage] = useState(1);
  const [auditTotal, setAuditTotal] = useState(0);

  // Change password modal
  const [pwOpen, setPwOpen] = useState(false);
  const [oldPw, setOldPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [savingPw, setSavingPw] = useState(false);

  const notify = useCallback(
    (msg: string, type: 'success' | 'error' = 'success') => {
      show({ message: msg, type });
    },
    [show]
  );

  useEffect(() => {
    if (!bootstrapLoaded) loadBootstrap();
    if (!adminChecked) refreshAdmin();
  }, [bootstrapLoaded, adminChecked, loadBootstrap, refreshAdmin]);

  const loadDashboard = useCallback(async () => {
    try {
      const res = await getAdminDashboard();
      if (res.data) setDashboard(res.data);
    } catch {
      // ignore
    }
  }, []);

  const loadAudit = useCallback(async (pageNum: number) => {
    try {
      const res = await listAdminAuditLogs(pageNum, 25);
      setAuditLogs(res.data?.logs || []);
      setAuditTotal(res.data?.total || 0);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    if (!admin) return;
    if (activeTab === 'overview') loadDashboard();
    if (activeTab === 'audit') loadAudit(auditPage);
  }, [admin, activeTab, auditPage, loadDashboard, loadAudit]);

  if (!adminChecked) {
    return (
      <div className="min-h-screen editorial-hero-bg flex items-center justify-center">
        <div className="w-8 h-8 rounded-full border-2 border-brand-200 border-t-brand-500 animate-spin" />
      </div>
    );
  }

  if (!admin) {
    return <Navigate to="/admin/login" replace />;
  }

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingPw(true);
    try {
      await changeAdminPassword(oldPw, newPw);
      notify('管理员密码已更新（SQL 即时生效）', 'success');
      setPwOpen(false);
      setOldPw('');
      setNewPw('');
    } catch (err: any) {
      notify(err?.response?.data?.error?.message || '修改密码失败', 'error');
    } finally {
      setSavingPw(false);
    }
  };

  return (
    <div className="min-h-screen bg-background-primary flex flex-col">
      {/* 顶部栏 */}
      <header className="sticky top-0 z-30 h-16 bg-background-elevated/95 backdrop-blur-xl border-b border-border-primary px-4 md:px-6 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <BrandLockup compact onClick={() => setActiveTab('overview')} />
          <span className="hidden sm:inline-flex px-2.5 py-0.5 rounded-full text-xs font-semibold bg-brand-pale text-brand-ink border border-brand-border">
            管理后台
          </span>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate('/')}
            icon={<ExternalLink size={14} />}
          >
            <span className="hidden sm:inline">访问教师端</span>
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setPwOpen(true)}
            icon={<KeyRound size={14} />}
          >
            <span className="hidden sm:inline">改密</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={async () => {
              await signOutAdmin();
              navigate('/admin/login', { replace: true });
            }}
            icon={<LogOut size={14} />}
          >
            退出（{admin.display_name}）
          </Button>
        </div>
      </header>

      <div className="flex-1 flex flex-col md:flex-row max-w-[1440px] w-full mx-auto">
        {/* 左侧导航栏 */}
        <aside className="w-full md:w-60 flex-shrink-0 border-b md:border-b-0 md:border-r border-border-primary bg-background-secondary/40 p-3 md:p-4">
          <nav className="flex md:flex-col gap-1 overflow-x-auto md:overflow-visible">
            {NAV_ITEMS.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => {
                  if (item.key === 'teachers') setTeacherPresetFilter('all');
                  setActiveTab(item.key);
                }}
                className={cn(
                  'flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-sm font-medium whitespace-nowrap transition-all',
                  activeTab === item.key
                    ? 'bg-brand-500 text-white shadow-sm'
                    : 'text-foreground-secondary hover:bg-background-hover hover:text-foreground-primary'
                )}
              >
                {item.icon}
                <span>{item.label}</span>
                {item.key === 'teachers' && (dashboard?.teachers.pending || 0) > 0 && (
                  <span
                    className={cn(
                      'ml-auto px-1.5 py-0.5 text-[10px] rounded-full font-bold',
                      activeTab === 'teachers' ? 'bg-white/20 text-white' : 'bg-brand-pale text-brand-600'
                    )}
                  >
                    {dashboard?.teachers.pending}
                  </span>
                )}
              </button>
            ))}
          </nav>
        </aside>

        {/* 主内容区 */}
        <main className="flex-1 p-5 md:p-8 min-w-0">
          {activeTab === 'overview' && (
            <div className="space-y-6">
              <div>
                <h1 className="text-xl font-bold text-foreground-primary">平台运行概览</h1>
                <p className="text-xs text-foreground-secondary mt-1">
                  实时查看教师认证授权状况、备课活跃度与当前准入策略。
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="p-5 rounded-2xl bg-background-elevated border border-border-primary shadow-warm">
                  <div className="flex items-center justify-between text-xs text-foreground-secondary">
                    <span>已授权教师</span>
                    <CheckCircle2 size={16} className="text-emerald-600" />
                  </div>
                  <div className="text-3xl font-extrabold text-foreground-primary mt-2">
                    {dashboard?.teachers.approved ?? 0}
                  </div>
                  <div className="text-xs text-foreground-tertiary mt-1">
                    累计注册 {dashboard?.teachers.total ?? 0} 位
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setTeacherPresetFilter('pending');
                    setActiveTab('teachers');
                  }}
                  className="text-left p-5 rounded-2xl bg-background-elevated border border-brand-border hover:border-brand-500 shadow-warm transition-colors"
                >
                  <div className="flex items-center justify-between text-xs text-brand-ink">
                    <span>待审核授权</span>
                    <Clock size={16} className="text-brand-500" />
                  </div>
                  <div className="text-3xl font-extrabold text-brand-600 mt-2">
                    {dashboard?.teachers.pending ?? 0}
                  </div>
                  <div className="text-xs text-foreground-tertiary mt-1">点击前往审核处理 →</div>
                </button>

                <div className="p-5 rounded-2xl bg-background-elevated border border-border-primary shadow-warm">
                  <div className="flex items-center justify-between text-xs text-foreground-secondary">
                    <span>累计备课课件</span>
                    <BookOpen size={16} className="text-brand-500" />
                  </div>
                  <div className="text-3xl font-extrabold text-foreground-primary mt-2">
                    {dashboard?.projects.total ?? 0}
                  </div>
                  <div className="text-xs text-foreground-tertiary mt-1">
                    今日新建 {dashboard?.projects.today_created ?? 0} 份
                  </div>
                </div>

                <div className="p-5 rounded-2xl bg-background-elevated border border-border-primary shadow-warm">
                  <div className="flex items-center justify-between text-xs text-foreground-secondary">
                    <span>今日生成版面</span>
                    <ImageIcon size={16} className="text-brand-500" />
                  </div>
                  <div className="text-3xl font-extrabold text-foreground-primary mt-2">
                    {dashboard?.projects.today_images ?? 0}
                  </div>
                  <div className="text-xs text-foreground-tertiary mt-1">
                    短信验证：{dashboard?.policy.sms_enabled ? '已启用' : '未启用'}
                  </div>
                </div>
              </div>

              {/* 近 7 日趋势 */}
              <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4">
                <h3 className="text-sm font-semibold text-foreground-primary">近 7 日备课活跃度</h3>
                <div className="grid grid-cols-7 gap-2 items-end h-36 pt-4">
                  {(dashboard?.trend_7d || []).map((item) => {
                    const maxVal = Math.max(
                      1,
                      ...(dashboard?.trend_7d || []).map((x) => Math.max(x.projects, x.images))
                    );
                    const imgH = Math.max(6, Math.round((item.images / maxVal) * 96));
                    const projH = Math.max(6, Math.round((item.projects / maxVal) * 96));
                    return (
                      <div key={item.date} className="flex flex-col items-center gap-1.5">
                        <div className="flex items-end gap-1 h-24">
                          <div
                            style={{ height: `${projH}%` }}
                            className="w-3 rounded-t bg-brand-500"
                            title={`新建课件：${item.projects}`}
                          />
                          <div
                            style={{ height: `${imgH}%` }}
                            className="w-3 rounded-t bg-brand-200 dark:bg-brand-700"
                            title={`生成版面：${item.images}`}
                          />
                        </div>
                        <span className="text-[10px] text-foreground-tertiary">{item.date.slice(5)}</span>
                      </div>
                    );
                  })}
                </div>
                <div className="flex items-center gap-4 text-xs text-foreground-tertiary">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-sm bg-brand-500 inline-block" /> 新建课件
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-sm bg-brand-200 dark:bg-brand-700 inline-block" /> 生成版面页数
                  </span>
                </div>
              </div>

              {/* 快捷引导卡片 */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <button
                  type="button"
                  onClick={() => setActiveTab('ai')}
                  className="text-left p-5 rounded-2xl bg-background-secondary/70 border border-border-primary hover:border-brand-border transition-colors space-y-1"
                >
                  <div className="text-sm font-semibold text-foreground-primary">1. 配置全局 AI 模型服务</div>
                  <p className="text-xs text-foreground-secondary">
                    在此集中配置文本、图像与文档解析模型并运行连通性测试，全站教师免配置直接使用。
                  </p>
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab('sms')}
                  className="text-left p-5 rounded-2xl bg-background-secondary/70 border border-border-primary hover:border-brand-border transition-colors space-y-1"
                >
                  <div className="text-sm font-semibold text-foreground-primary">2. 配置阿里云短信验证</div>
                  <p className="text-xs text-foreground-secondary">
                    填写 AccessKey ID / Secret 即可热开启短信验证，SignName 与 TemplateCode 留空自动用默认值。
                  </p>
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab('platform')}
                  className="text-left p-5 rounded-2xl bg-background-secondary/70 border border-border-primary hover:border-brand-border transition-colors space-y-1"
                >
                  <div className="text-sm font-semibold text-foreground-primary">3. 设置审核开关与防刷限额</div>
                  <p className="text-xs text-foreground-secondary">
                    按需切换「自动授权 / 人工审批」，创建教研邀请码与调整每日限额，全 SQL 热生效。
                  </p>
                </button>
              </div>
            </div>
          )}

          {activeTab === 'teachers' && (
            <AdminTeachersPanel initialStatus={teacherPresetFilter} onNotify={notify} />
          )}

          {activeTab === 'ai' && (
            <div className="max-w-4xl space-y-4">
              <div>
                <h2 className="text-xl font-bold text-foreground-primary">全局 AI 模型服务配置（SQL 热生效）</h2>
                <p className="text-xs text-foreground-secondary mt-1">
                  此处配置仅供平台管理员维护，保存后自动同步至后端运行环境并刷新模型缓存，全站教师无感直接使用。
                </p>
              </div>
              <div className="rounded-2xl bg-background-elevated border border-border-primary p-6 shadow-warm">
                <Settings />
              </div>
            </div>
          )}

          {activeTab === 'export' && <AdminExportPanel onNotify={notify} />}

          {activeTab === 'storage' && <AdminStoragePanel onNotify={notify} />}

          {activeTab === 'sms' && <AdminSmsPanel onNotify={notify} />}

          {activeTab === 'platform' && <AdminPlatformPanel onNotify={notify} />}

          {activeTab === 'audit' && (
            <div className="space-y-4">
              <div>
                <h2 className="text-xl font-bold text-foreground-primary">管理员操作审计日志</h2>
                <p className="text-xs text-foreground-secondary mt-1">
                  完整记录每次教师授权审批、停用、额度调整与配置修改。
                </p>
              </div>
              <div className="rounded-2xl bg-background-elevated border border-border-primary overflow-hidden shadow-warm">
                <table className="w-full text-left text-xs">
                  <thead className="bg-background-secondary/80 text-foreground-secondary border-b border-border-primary">
                    <tr>
                      <th className="py-3 px-4 font-medium">时间</th>
                      <th className="py-3 px-4 font-medium">管理员</th>
                      <th className="py-3 px-4 font-medium">动作</th>
                      <th className="py-3 px-4 font-medium">对象</th>
                      <th className="py-3 px-4 font-medium">详情</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-secondary">
                    {auditLogs.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="py-10 text-center text-foreground-tertiary">
                          暂无操作记录
                        </td>
                      </tr>
                    ) : (
                      auditLogs.map((log) => (
                        <tr key={log.id} className="hover:bg-background-hover/50">
                          <td className="py-2.5 px-4 text-foreground-tertiary whitespace-nowrap">
                            {log.created_at ? new Date(log.created_at).toLocaleString('zh-CN') : '—'}
                          </td>
                          <td className="py-2.5 px-4 font-medium text-foreground-primary">{log.admin_username}</td>
                          <td className="py-2.5 px-4 font-mono text-brand-600">{log.action}</td>
                          <td className="py-2.5 px-4 text-foreground-secondary">
                            {log.target_type} {log.target_id}
                          </td>
                          <td className="py-2.5 px-4 text-foreground-tertiary max-w-md truncate">
                            {JSON.stringify(log.detail)}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
                <div className="px-4 py-3 border-t border-border-secondary flex items-center justify-between text-xs text-foreground-secondary">
                  <span>共 {auditTotal} 条记录</span>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={auditPage <= 1}
                      onClick={() => setAuditPage((p) => Math.max(1, p - 1))}
                    >
                      上一页
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={auditPage * 25 >= auditTotal}
                      onClick={() => setAuditPage((p) => p + 1)}
                    >
                      下一页
                    </Button>
                  </div>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>

      {/* 修改管理员密码弹窗 */}
      <Modal isOpen={pwOpen} onClose={() => setPwOpen(false)} title="修改当前管理员密码" size="sm">
        <form onSubmit={handlePasswordChange} className="space-y-4">
          <Input
            label="当前密码"
            type="password"
            value={oldPw}
            onChange={(e) => setOldPw(e.target.value)}
            required
          />
          <Input
            label="新密码（至少 6 位）"
            type="password"
            value={newPw}
            onChange={(e) => setNewPw(e.target.value)}
            required
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setPwOpen(false)}>
              取消
            </Button>
            <Button type="submit" loading={savingPw}>
              保存密码
            </Button>
          </div>
        </form>
      </Modal>

      <ToastContainer />
    </div>
  );
};
