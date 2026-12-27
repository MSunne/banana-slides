import React, { useCallback, useEffect, useState } from 'react';
import {
  Search,
  CheckCircle2,
  XCircle,
  ShieldOff,
  RotateCcw,
  Eye,
  Edit3,
  KeyRound,
  RefreshCw,
} from 'lucide-react';
import {
  authorizeAdminTeacher,
  batchAuthorizeAdminTeachers,
  getAdminTeacherDetail,
  listAdminTeachers,
  resetAdminTeacherPassword,
  updateAdminTeacher,
  type TeacherProfile,
  type TeacherQuota,
} from '@/api/platform';
import { Button, Input, Modal, TeacherAvatar } from '@/components/shared';
import { cn } from '@/utils';

const STATUS_TABS = [
  { key: 'all', label: '全部教师' },
  { key: 'pending', label: '待审核授权' },
  { key: 'approved', label: '已授权' },
  { key: 'rejected', label: '已驳回' },
  { key: 'disabled', label: '已停用' },
];

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  approved: {
    label: '已授权',
    cls: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-900/50',
  },
  pending: {
    label: '待审核',
    cls: 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:border-amber-900/50',
  },
  rejected: {
    label: '已驳回',
    cls: 'bg-red-50 text-red-600 border-red-200 dark:bg-red-950/40 dark:text-red-300 dark:border-red-900/50',
  },
  disabled: {
    label: '已停用',
    cls: 'bg-stone-100 text-stone-600 border-stone-200 dark:bg-stone-800 dark:text-stone-400 dark:border-stone-700',
  },
};

function fmtTime(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
}

interface AdminTeachersPanelProps {
  initialStatus?: string;
  onNotify: (msg: string, type?: 'success' | 'error') => void;
}

export const AdminTeachersPanel: React.FC<AdminTeachersPanelProps> = ({ initialStatus = 'all', onNotify }) => {
  const [statusFilter, setStatusFilter] = useState(initialStatus);
  const [keyword, setKeyword] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [teachers, setTeachers] = useState<TeacherProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  // Detail modal
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailData, setDetailData] = useState<
    (TeacherProfile & {
      quota: TeacherQuota;
      recent_projects: Array<{
        project_id: string;
        title: string;
        creation_type: string;
        status: string;
        page_count: number;
        created_at: string | null;
        updated_at: string | null;
      }>;
    }) | null
  >(null);

  // Edit modal
  const [editing, setEditing] = useState<TeacherProfile | null>(null);
  const [editForm, setEditForm] = useState({
    name: '',
    school: '',
    stage: '',
    subject: '',
    admin_note: '',
    daily_project_limit: '',
    daily_image_limit: '',
  });
  const [savingEdit, setSavingEdit] = useState(false);

  // Reject / disable reason modal
  const [authModal, setAuthModal] = useState<{
    teacher: TeacherProfile;
    action: 'reject' | 'disable';
  } | null>(null);
  const [authReason, setAuthReason] = useState('');

  // Reset password modal
  const [resetTarget, setResetTarget] = useState<TeacherProfile | null>(null);
  const [resetPw, setResetPw] = useState('');

  const pageSize = 15;

  const fetchList = useCallback(async () => {
    setLoading(true);
    try {
      const res = await listAdminTeachers({
        status: statusFilter,
        q: keyword.trim() || undefined,
        page,
        page_size: pageSize,
      });
      setTeachers(res.data?.teachers || []);
      setTotal(res.data?.total || 0);
      setSelectedIds([]);
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '加载教师列表失败', 'error');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, keyword, page, onNotify]);

  useEffect(() => {
    fetchList();
  }, [fetchList]);

  useEffect(() => {
    if (initialStatus) {
      setStatusFilter(initialStatus);
      setPage(1);
    }
  }, [initialStatus]);

  const handleQuickAuthorize = async (
    teacher: TeacherProfile,
    action: 'approve' | 'enable' | 'reject' | 'disable',
    reason?: string
  ) => {
    try {
      const res = await authorizeAdminTeacher(teacher.id, action, reason);
      onNotify(res.message || '授权状态已更新', 'success');
      fetchList();
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '操作失败', 'error');
    }
  };

  const handleBatch = async (action: 'approve' | 'disable') => {
    if (selectedIds.length === 0) return;
    try {
      const res = await batchAuthorizeAdminTeachers(selectedIds, action);
      onNotify(res.message || '批量操作成功', 'success');
      fetchList();
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '批量操作失败', 'error');
    }
  };

  const openDetail = async (teacher: TeacherProfile) => {
    setDetailLoading(true);
    setDetailData(null);
    try {
      const res = await getAdminTeacherDetail(teacher.id);
      if (res.data) setDetailData(res.data);
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '获取详情失败', 'error');
    } finally {
      setDetailLoading(false);
    }
  };

  const openEdit = (t: TeacherProfile) => {
    setEditing(t);
    setEditForm({
      name: t.name,
      school: t.school,
      stage: t.stage || '',
      subject: t.subject || '',
      admin_note: t.admin_note || '',
      daily_project_limit: t.daily_project_limit != null ? String(t.daily_project_limit) : '',
      daily_image_limit: t.daily_image_limit != null ? String(t.daily_image_limit) : '',
    });
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setSavingEdit(true);
    try {
      await updateAdminTeacher(editing.id, {
        name: editForm.name.trim(),
        school: editForm.school.trim(),
        stage: editForm.stage.trim(),
        subject: editForm.subject.trim(),
        admin_note: editForm.admin_note.trim(),
        daily_project_limit:
          editForm.daily_project_limit.trim() === '' ? null : Number(editForm.daily_project_limit),
        daily_image_limit:
          editForm.daily_image_limit.trim() === '' ? null : Number(editForm.daily_image_limit),
      });
      onNotify('教师资料与个人额度已保存（即时生效）', 'success');
      setEditing(null);
      fetchList();
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '保存失败', 'error');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetTarget) return;
    try {
      await resetAdminTeacherPassword(resetTarget.id, resetPw.trim());
      onNotify(`已重置 ${resetTarget.name}老师 的登录密码`, 'success');
      setResetTarget(null);
      setResetPw('');
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '重置密码失败', 'error');
    }
  };

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const allSelected = teachers.length > 0 && selectedIds.length === teachers.length;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-foreground-primary">教师用户与授权管理</h2>
          <p className="text-xs text-foreground-secondary mt-0.5">
            查看全部认证教师、审核授权或撤销权限、调整单人每日额度，所有变更写入 SQL 立即生效。
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={fetchList} icon={<RefreshCw size={14} />}>
          刷新列表
        </Button>
      </div>

      {/* 筛选与搜索栏 */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 bg-background-elevated p-4 rounded-2xl border border-border-primary">
        <div className="flex flex-wrap gap-1.5">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => {
                setStatusFilter(tab.key);
                setPage(1);
              }}
              className={cn(
                'px-3.5 py-1.5 rounded-full text-xs font-medium transition-colors',
                statusFilter === tab.key
                  ? 'bg-brand-500 text-white shadow-sm'
                  : 'bg-background-secondary text-foreground-secondary hover:text-foreground-primary'
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <div className="relative flex-1 sm:w-64">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-foreground-tertiary" />
            <input
              type="text"
              placeholder="搜索姓名、手机号、学校、学科"
              value={keyword}
              onChange={(e) => {
                setKeyword(e.target.value);
                setPage(1);
              }}
              className="w-full h-9 pl-9 pr-3 rounded-full border border-border-primary bg-background-primary text-xs text-foreground-primary focus:outline-none focus:border-brand-400"
            />
          </div>
          {selectedIds.length > 0 && (
            <div className="flex items-center gap-1.5">
              <Button size="sm" onClick={() => handleBatch('approve')}>
                批量授权 ({selectedIds.length})
              </Button>
              <Button size="sm" variant="danger" onClick={() => handleBatch('disable')}>
                批量停用
              </Button>
            </div>
          )}
        </div>
      </div>

      {/* 教师表格 */}
      <div className="rounded-2xl bg-background-elevated border border-border-primary overflow-hidden shadow-warm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-background-secondary/80 text-xs text-foreground-secondary border-b border-border-primary">
              <tr>
                <th className="py-3 pl-4 pr-2 w-8">
                  <input
                    type="checkbox"
                    checked={allSelected}
                    onChange={(e) => setSelectedIds(e.target.checked ? teachers.map((t) => t.id) : [])}
                    className="accent-[#E46525]"
                  />
                </th>
                <th className="py-3 px-3 font-medium">教师信息</th>
                <th className="py-3 px-3 font-medium">学校 / 学科</th>
                <th className="py-3 px-3 font-medium">授权状态</th>
                <th className="py-3 px-3 font-medium">课件与今日用量</th>
                <th className="py-3 px-3 font-medium">入驻 / 最近登录</th>
                <th className="py-3 px-4 font-medium text-right">管理与授权操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-secondary">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-sm text-foreground-tertiary">
                    正在加载教师列表...
                  </td>
                </tr>
              ) : teachers.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-sm text-foreground-tertiary">
                    暂无符合条件的教师记录
                  </td>
                </tr>
              ) : (
                teachers.map((t) => {
                  const badge = STATUS_BADGE[t.status] || STATUS_BADGE.pending;
                  return (
                    <tr key={t.id} className="hover:bg-background-hover/50 transition-colors">
                      <td className="py-3 pl-4 pr-2">
                        <input
                          type="checkbox"
                          checked={selectedIds.includes(t.id)}
                          onChange={() => toggleSelect(t.id)}
                          className="accent-[#E46525]"
                        />
                      </td>
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-2.5">
                          <TeacherAvatar avatarUrl={t.avatar_url} name={t.name} size="sm" />
                          <div>
                            <div className="font-semibold text-foreground-primary">{t.name}</div>
                            <div className="text-xs text-foreground-tertiary font-mono">{t.phone}</div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-3">
                        <div className="text-foreground-primary text-xs font-medium">{t.school}</div>
                        <div className="text-[11px] text-foreground-tertiary mt-0.5">
                          {[t.stage, t.subject].filter(Boolean).join(' · ') || '未填学科'}
                        </div>
                      </td>
                      <td className="py-3 px-3">
                        <span
                          className={cn(
                            'inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border',
                            badge.cls
                          )}
                        >
                          {badge.label}
                        </span>
                        {t.authorized_by && (
                          <div className="text-[11px] text-foreground-tertiary mt-0.5">
                            操作：{t.authorized_by === 'auto' ? '自动通过' : t.authorized_by}
                          </div>
                        )}
                      </td>
                      <td className="py-3 px-3 text-xs text-foreground-secondary space-y-0.5">
                        <div>累计课件：{t.project_count ?? 0} 份</div>
                        <div>
                          今日：{t.today_projects ?? 0}/{t.effective_daily_project_limit || '不限'} 份 ·{' '}
                          {t.today_images ?? 0}/{t.effective_daily_image_limit || '不限'} 页
                        </div>
                      </td>
                      <td className="py-3 px-3 text-xs text-foreground-tertiary space-y-0.5">
                        <div>入驻：{fmtTime(t.created_at)}</div>
                        <div>登录：{fmtTime(t.last_login_at)}</div>
                      </td>
                      <td className="py-3 px-4">
                        <div className="flex items-center justify-end gap-1 flex-wrap">
                          <button
                            type="button"
                            onClick={() => openDetail(t)}
                            className="p-1.5 rounded-lg text-foreground-secondary hover:bg-background-secondary hover:text-brand-600"
                            title="查看详情与课件"
                          >
                            <Eye size={15} />
                          </button>
                          <button
                            type="button"
                            onClick={() => openEdit(t)}
                            className="p-1.5 rounded-lg text-foreground-secondary hover:bg-background-secondary hover:text-brand-600"
                            title="编辑资料与额度"
                          >
                            <Edit3 size={15} />
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setResetTarget(t);
                              setResetPw('');
                            }}
                            className="p-1.5 rounded-lg text-foreground-secondary hover:bg-background-secondary hover:text-brand-600"
                            title="重置登录密码"
                          >
                            <KeyRound size={15} />
                          </button>

                          {t.status !== 'approved' && (
                            <button
                              type="button"
                              onClick={() => handleQuickAuthorize(t, 'approve')}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100"
                            >
                              <CheckCircle2 size={13} />
                              授权通过
                            </button>
                          )}

                          {t.status === 'pending' && (
                            <button
                              type="button"
                              onClick={() => {
                                setAuthModal({ teacher: t, action: 'reject' });
                                setAuthReason('');
                              }}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-red-50 text-red-600 border border-red-200 hover:bg-red-100"
                            >
                              <XCircle size={13} />
                              驳回
                            </button>
                          )}

                          {t.status === 'approved' && (
                            <button
                              type="button"
                              onClick={() => {
                                setAuthModal({ teacher: t, action: 'disable' });
                                setAuthReason('');
                              }}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-stone-100 text-stone-700 border border-stone-200 hover:bg-red-50 hover:text-red-600 hover:border-red-200"
                            >
                              <ShieldOff size={13} />
                              撤销/停用
                            </button>
                          )}

                          {t.status === 'disabled' && (
                            <button
                              type="button"
                              onClick={() => handleQuickAuthorize(t, 'enable')}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-brand-pale text-brand-ink border border-brand-border"
                            >
                              <RotateCcw size={13} />
                              恢复授权
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* 分页 */}
        <div className="px-4 py-3 border-t border-border-secondary flex items-center justify-between text-xs text-foreground-secondary">
          <span>共 {total} 位教师</span>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="ghost"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              上一页
            </Button>
            <span>
              第 {page} / {totalPages} 页
            </span>
            <Button
              size="sm"
              variant="ghost"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              下一页
            </Button>
          </div>
        </div>
      </div>

      {/* 查看教师详情弹窗 */}
      <Modal
        isOpen={detailLoading || detailData !== null}
        onClose={() => setDetailData(null)}
        title="教师详情与备课记录"
        size="lg"
      >
        {detailLoading || !detailData ? (
          <div className="py-10 text-center text-sm text-foreground-secondary">加载中...</div>
        ) : (
          <div className="space-y-5">
            <div className="flex items-center gap-4 p-4 rounded-2xl bg-background-secondary/70 border border-border-primary">
              <TeacherAvatar avatarUrl={detailData.avatar_url} name={detailData.name} size="lg" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-lg font-bold text-foreground-primary">{detailData.name}</span>
                  <span className="text-xs px-2.5 py-0.5 rounded-full bg-brand-pale text-brand-ink border border-brand-border">
                    {STATUS_BADGE[detailData.status]?.label || detailData.status}
                  </span>
                </div>
                <div className="text-xs text-foreground-secondary mt-1">
                  {detailData.school} · {[detailData.stage, detailData.subject].filter(Boolean).join(' / ') || '未填学段学科'}
                </div>
                <div className="text-xs text-foreground-tertiary mt-0.5 font-mono">
                  手机：{detailData.phone} {detailData.invite_code_used ? `· 邀请码：${detailData.invite_code_used}` : ''}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-3 text-center">
              <div className="p-3 rounded-xl bg-background-secondary/60 border border-border-primary">
                <div className="text-xs text-foreground-tertiary">累计课件</div>
                <div className="text-lg font-bold text-foreground-primary mt-0.5">
                  {detailData.quota.total_projects}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-background-secondary/60 border border-border-primary">
                <div className="text-xs text-foreground-tertiary">今日新建 / 限额</div>
                <div className="text-lg font-bold text-foreground-primary mt-0.5">
                  {detailData.quota.today_projects} / {detailData.quota.daily_project_limit || '不限'}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-background-secondary/60 border border-border-primary">
                <div className="text-xs text-foreground-tertiary">今日生图 / 限额</div>
                <div className="text-lg font-bold text-foreground-primary mt-0.5">
                  {detailData.quota.today_images} / {detailData.quota.daily_image_limit || '不限'}
                </div>
              </div>
            </div>

            <div>
              <h4 className="text-sm font-semibold text-foreground-primary mb-2">
                最近课件（{detailData.recent_projects.length}）
              </h4>
              {detailData.recent_projects.length === 0 ? (
                <p className="text-xs text-foreground-tertiary py-4 text-center">该教师尚未创建课件</p>
              ) : (
                <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                  {detailData.recent_projects.map((p) => (
                    <div
                      key={p.project_id}
                      className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-background-secondary/50 border border-border-secondary text-xs"
                    >
                      <div className="min-w-0 flex-1 pr-3">
                        <div className="font-medium text-foreground-primary truncate">{p.title}</div>
                        <div className="text-foreground-tertiary mt-0.5">
                          {p.page_count} 页 · 更新于 {fmtTime(p.updated_at)}
                        </div>
                      </div>
                      <span className="px-2 py-0.5 rounded bg-background-elevated border border-border-primary text-foreground-secondary">
                        {p.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* 编辑资料与单人额度弹窗 */}
      <Modal isOpen={editing !== null} onClose={() => setEditing(null)} title="编辑教师资料与个人额度" size="md">
        <form onSubmit={handleSaveEdit} className="space-y-3.5">
          <div className="grid grid-cols-2 gap-3">
            <Input
              label="姓名"
              value={editForm.name}
              onChange={(e) => setEditForm((f) => ({ ...f, name: e.target.value }))}
              required
            />
            <Input
              label="学校"
              value={editForm.school}
              onChange={(e) => setEditForm((f) => ({ ...f, school: e.target.value }))}
              required
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Input
              label="学段"
              value={editForm.stage}
              onChange={(e) => setEditForm((f) => ({ ...f, stage: e.target.value }))}
            />
            <Input
              label="学科"
              value={editForm.subject}
              onChange={(e) => setEditForm((f) => ({ ...f, subject: e.target.value }))}
            />
          </div>
          <div className="grid grid-cols-2 gap-3 pt-2 border-t border-border-secondary">
            <Input
              label="单人每日新建上限"
              type="number"
              min={0}
              placeholder="留空=沿用全局，0=不限"
              value={editForm.daily_project_limit}
              onChange={(e) => setEditForm((f) => ({ ...f, daily_project_limit: e.target.value }))}
            />
            <Input
              label="单人每日生图上限"
              type="number"
              min={0}
              placeholder="留空=沿用全局，0=不限"
              value={editForm.daily_image_limit}
              onChange={(e) => setEditForm((f) => ({ ...f, daily_image_limit: e.target.value }))}
            />
          </div>
          <Input
            label="管理员备注"
            placeholder="仅管理员可见"
            value={editForm.admin_note}
            onChange={(e) => setEditForm((f) => ({ ...f, admin_note: e.target.value }))}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => setEditing(null)}>
              取消
            </Button>
            <Button type="submit" loading={savingEdit}>
              保存并实时生效
            </Button>
          </div>
        </form>
      </Modal>

      {/* 驳回或停用原因弹窗 */}
      <Modal
        isOpen={authModal !== null}
        onClose={() => setAuthModal(null)}
        title={authModal?.action === 'reject' ? '驳回教师认证申请' : '撤销授权并停用账号'}
        size="sm"
      >
        <div className="space-y-4">
          <p className="text-sm text-foreground-secondary">
            操作对象：<strong>{authModal?.teacher.name}</strong>（{authModal?.teacher.school}）
          </p>
          <Input
            label={authModal?.action === 'reject' ? '驳回原因（展示给该教师）' : '停用备注（选填）'}
            placeholder={authModal?.action === 'reject' ? '例如：请填写完整学校全称' : '例如：异常调用暂停授权'}
            value={authReason}
            onChange={(e) => setAuthReason(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setAuthModal(null)}>
              取消
            </Button>
            <Button
              variant="danger"
              onClick={async () => {
                if (!authModal) return;
                await handleQuickAuthorize(authModal.teacher, authModal.action, authReason.trim());
                setAuthModal(null);
              }}
            >
              确认执行
            </Button>
          </div>
        </div>
      </Modal>

      {/* 重置密码弹窗 */}
      <Modal isOpen={resetTarget !== null} onClose={() => setResetTarget(null)} title="重置教师登录密码" size="sm">
        <form onSubmit={handleResetPassword} className="space-y-4">
          <p className="text-sm text-foreground-secondary">
            为 <strong>{resetTarget?.name}老师</strong>（{resetTarget?.phone}）设置新的登录密码：
          </p>
          <Input
            type="text"
            placeholder="请输入至少 6 位新密码"
            value={resetPw}
            onChange={(e) => setResetPw(e.target.value)}
            required
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setResetTarget(null)}>
              取消
            </Button>
            <Button type="submit">确认重置</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
