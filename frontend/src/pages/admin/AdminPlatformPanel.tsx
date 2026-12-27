import React, { useEffect, useRef, useState } from 'react';
import { Save, Upload, Plus, Trash2, KeyRound, FileText, Shield, Users } from 'lucide-react';
import {
  createAdminAccount,
  createAdminInviteCode,
  deleteAdminInviteCode,
  getAdminPlatformSettings,
  listAdminAccounts,
  listAdminInviteCodes,
  updateAdminAccount,
  updateAdminInviteCode,
  updateAdminPlatformSettings,
  uploadAdminBrandLogo,
  type AdminUserInfo,
  type InviteCodeItem,
  type PlatformAdminSettings,
} from '@/api/platform';
import { useAuthStore } from '@/store/useAuthStore';
import { BrandMark, Button, Input, Textarea } from '@/components/shared';

interface AdminPlatformPanelProps {
  onNotify: (msg: string, type?: 'success' | 'error') => void;
}

export const AdminPlatformPanel: React.FC<AdminPlatformPanelProps> = ({ onNotify }) => {
  const loadBootstrap = useAuthStore((s) => s.loadBootstrap);
  const currentAdmin = useAuthStore((s) => s.admin);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploadingLogo, setUploadingLogo] = useState(false);
  const logoInputRef = useRef<HTMLInputElement>(null);

  const [form, setForm] = useState<Partial<PlatformAdminSettings>>({});
  const [invites, setInvites] = useState<InviteCodeItem[]>([]);
  const [newInvite, setNewInvite] = useState({ code: '', label: '', school_hint: '', max_uses: '0', auto_approve: true });
  const [admins, setAdmins] = useState<AdminUserInfo[]>([]);
  const [newAdmin, setNewAdmin] = useState({ username: '', password: '', display_name: '', role: 'operator' as 'super_admin' | 'operator' });

  const loadAll = async () => {
    setLoading(true);
    try {
      const [psRes, invRes, admRes] = await Promise.all([
        getAdminPlatformSettings(),
        listAdminInviteCodes(),
        listAdminAccounts(),
      ]);
      if (psRes.data) setForm(psRes.data);
      setInvites(invRes.data?.invite_codes || []);
      setAdmins(admRes.data?.admins || []);
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '加载平台配置失败', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSavePlatform = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await updateAdminPlatformSettings({
        brand_name: form.brand_name,
        brand_subtitle: form.brand_subtitle,
        brand_tagline: form.brand_tagline,
        footer_copyright: form.footer_copyright,
        icp_number: form.icp_number,
        contact_info: form.contact_info,
        allow_registration: form.allow_registration,
        teacher_auto_approve: form.teacher_auto_approve,
        require_invite_code: form.require_invite_code,
        default_daily_project_limit: Number(form.default_daily_project_limit ?? 3),
        default_daily_image_limit: Number(form.default_daily_image_limit ?? 80),
        default_total_project_limit: Number(form.default_total_project_limit ?? 0),
        terms_version: form.terms_version,
        terms_content: form.terms_content,
        privacy_content: form.privacy_content,
      });
      if (res.data) setForm(res.data);
      await loadBootstrap();
      onNotify('平台配置已保存至 SQL 并全站热生效', 'success');
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '保存失败', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleUploadLogo = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingLogo(true);
    try {
      const res = await uploadAdminBrandLogo(file);
      if (res.data?.brand_logo_url) {
        setForm((f) => ({ ...f, brand_logo_url: res.data!.brand_logo_url }));
        await loadBootstrap();
        onNotify('品牌 Logo 已更新并生效', 'success');
      }
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '上传 Logo 失败', 'error');
    } finally {
      setUploadingLogo(false);
      e.target.value = '';
    }
  };

  const handleClearLogo = async () => {
    try {
      const res = await updateAdminPlatformSettings({ clear_brand_logo: true });
      if (res.data) setForm(res.data);
      await loadBootstrap();
      onNotify('已恢复默认理想学书页矢量 Logo', 'success');
    } catch {
      onNotify('操作失败', 'error');
    }
  };

  const handleCreateInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await createAdminInviteCode({
        code: newInvite.code.trim() || undefined,
        label: newInvite.label.trim(),
        school_hint: newInvite.school_hint.trim() || undefined,
        max_uses: Number(newInvite.max_uses) || 0,
        auto_approve: newInvite.auto_approve,
      });
      setNewInvite({ code: '', label: '', school_hint: '', max_uses: '0', auto_approve: true });
      onNotify('邀请码已创建', 'success');
      const invRes = await listAdminInviteCodes();
      setInvites(invRes.data?.invite_codes || []);
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '创建邀请码失败', 'error');
    }
  };

  const handleCreateAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await createAdminAccount({
        username: newAdmin.username.trim(),
        password: newAdmin.password.trim(),
        display_name: newAdmin.display_name.trim() || newAdmin.username.trim(),
        role: newAdmin.role,
      });
      setNewAdmin({ username: '', password: '', display_name: '', role: 'operator' });
      onNotify('新管理员账号已写入 SQL', 'success');
      const admRes = await listAdminAccounts();
      setAdmins(admRes.data?.admins || []);
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '创建管理员失败', 'error');
    }
  };

  if (loading) {
    return <div className="py-12 text-center text-sm text-foreground-secondary">加载平台配置...</div>;
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-xl font-bold text-foreground-primary">平台配置、防刷配额、邀请码与合规协议</h2>
        <p className="text-xs text-foreground-secondary mt-1">
          所有配置持久化存储于 SQL 数据库，保存后全站立即生效，无需重启服务。
        </p>
      </div>

      <form onSubmit={handleSavePlatform} className="space-y-6">
        {/* 品牌配置 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-foreground-primary">品牌与站点信息</h3>
            <div className="flex items-center gap-3">
              <BrandMark size={36} />
              <input
                ref={logoInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/svg+xml"
                onChange={handleUploadLogo}
                className="hidden"
              />
              <Button
                type="button"
                variant="secondary"
                size="sm"
                loading={uploadingLogo}
                onClick={() => logoInputRef.current?.click()}
                icon={<Upload size={14} />}
              >
                上传 Logo
              </Button>
              {form.brand_logo_url && (
                <Button type="button" variant="ghost" size="sm" onClick={handleClearLogo}>
                  恢复默认
                </Button>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="平台名称"
              value={form.brand_name || ''}
              onChange={(e) => setForm((f) => ({ ...f, brand_name: e.target.value }))}
            />
            <Input
              label="页脚版权文案"
              value={form.footer_copyright || ''}
              onChange={(e) => setForm((f) => ({ ...f, footer_copyright: e.target.value }))}
            />
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="品牌副标题"
              value={form.brand_subtitle || ''}
              onChange={(e) => setForm((f) => ({ ...f, brand_subtitle: e.target.value }))}
            />
            <Input
              label="定位眉标"
              value={form.brand_tagline || ''}
              onChange={(e) => setForm((f) => ({ ...f, brand_tagline: e.target.value }))}
            />
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="ICP 备案号（选填）"
              placeholder="如：京ICP备XXXXXXXX号"
              value={form.icp_number || ''}
              onChange={(e) => setForm((f) => ({ ...f, icp_number: e.target.value }))}
            />
            <Input
              label="管理员联系方式（选填）"
              placeholder="如：教研支持微信 / 邮箱 / 电话"
              hint="会展示在页脚、账号停用提示及教师超出每日限额的「联系我们」弹窗中"
              value={form.contact_info || ''}
              onChange={(e) => setForm((f) => ({ ...f, contact_info: e.target.value }))}
            />
          </div>
        </div>

        {/* 教师准入与防刷配额 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground-primary">
            <Shield size={16} className="text-brand-500" />
            <span>教师准入授权策略与全局防刷限额</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <label className="flex items-center justify-between p-3.5 rounded-xl bg-background-secondary/60 border border-border-primary cursor-pointer">
              <div>
                <div className="text-xs font-semibold text-foreground-primary">开放新教师注册</div>
                <div className="text-[11px] text-foreground-tertiary">关闭后仅已注册老师可登</div>
              </div>
              <input
                type="checkbox"
                checked={Boolean(form.allow_registration)}
                onChange={(e) => setForm((f) => ({ ...f, allow_registration: e.target.checked }))}
                className="w-4 h-4 accent-[#E46525]"
              />
            </label>

            <label className="flex items-center justify-between p-3.5 rounded-xl bg-background-secondary/60 border border-border-primary cursor-pointer">
              <div>
                <div className="text-xs font-semibold text-foreground-primary">提交认证即自动授权</div>
                <div className="text-[11px] text-foreground-tertiary">关闭后需您在后台审批</div>
              </div>
              <input
                type="checkbox"
                checked={Boolean(form.teacher_auto_approve)}
                onChange={(e) => setForm((f) => ({ ...f, teacher_auto_approve: e.target.checked }))}
                className="w-4 h-4 accent-[#E46525]"
              />
            </label>

            <label className="flex items-center justify-between p-3.5 rounded-xl bg-background-secondary/60 border border-border-primary cursor-pointer">
              <div>
                <div className="text-xs font-semibold text-foreground-primary">强制邀请码入驻</div>
                <div className="text-[11px] text-foreground-tertiary">防外部陌生人刷取额度</div>
              </div>
              <input
                type="checkbox"
                checked={Boolean(form.require_invite_code)}
                onChange={(e) => setForm((f) => ({ ...f, require_invite_code: e.target.checked }))}
                className="w-4 h-4 accent-[#E46525]"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
            <Input
              label="每人每日新建课件上限"
              type="number"
              min={0}
              hint="默认 3 份，0 表示不限制"
              value={form.default_daily_project_limit ?? 3}
              onChange={(e) => setForm((f) => ({ ...f, default_daily_project_limit: Number(e.target.value) }))}
            />
            <Input
              label="每人每日生成版面上限"
              type="number"
              min={0}
              hint="0 表示不限制"
              value={form.default_daily_image_limit ?? 80}
              onChange={(e) => setForm((f) => ({ ...f, default_daily_image_limit: Number(e.target.value) }))}
            />
            <Input
              label="每人累计课件保存上限"
              type="number"
              min={0}
              hint="0 表示不限制"
              value={form.default_total_project_limit ?? 0}
              onChange={(e) => setForm((f) => ({ ...f, default_total_project_limit: Number(e.target.value) }))}
            />
          </div>
        </div>

        {/* 法律合规协议在线维护 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-foreground-primary">
              <FileText size={16} className="text-brand-500" />
              <span>服务协议与隐私保护政策（已预置合规版本，可随时修订）</span>
            </div>
            <div className="w-32">
              <Input
                placeholder="版本号"
                value={form.terms_version || ''}
                onChange={(e) => setForm((f) => ({ ...f, terms_version: e.target.value }))}
              />
            </div>
          </div>
          <Textarea
            label="《用户服务协议》（Markdown）"
            rows={6}
            value={form.terms_content || ''}
            onChange={(e) => setForm((f) => ({ ...f, terms_content: e.target.value }))}
          />
          <Textarea
            label="《个人信息与隐私保护政策》（Markdown）"
            rows={6}
            value={form.privacy_content || ''}
            onChange={(e) => setForm((f) => ({ ...f, privacy_content: e.target.value }))}
          />

          <div className="flex justify-end">
            <Button type="submit" loading={saving} icon={<Save size={15} />}>
              保存全部平台配置（SQL 热生效）
            </Button>
          </div>
        </div>
      </form>

      {/* 邀请码管理 */}
      <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-foreground-primary">
          <KeyRound size={16} className="text-brand-500" />
          <span>教研邀请码管理</span>
        </div>

        <form onSubmit={handleCreateInvite} className="grid grid-cols-1 sm:grid-cols-5 gap-2.5 items-end">
          <Input
            label="邀请码（留空自动生成）"
            placeholder="如：EDU-2026"
            value={newInvite.code}
            onChange={(e) => setNewInvite((v) => ({ ...v, code: e.target.value.toUpperCase() }))}
          />
          <Input
            label="备注说明"
            placeholder="如：实验中学物理组"
            value={newInvite.label}
            onChange={(e) => setNewInvite((v) => ({ ...v, label: e.target.value }))}
          />
          <Input
            label="次数上限（0=不限）"
            type="number"
            min={0}
            value={newInvite.max_uses}
            onChange={(e) => setNewInvite((v) => ({ ...v, max_uses: e.target.value }))}
          />
          <label className="flex items-center gap-2 h-11 px-3 rounded-xl border border-border-primary bg-background-primary text-xs cursor-pointer">
            <input
              type="checkbox"
              checked={newInvite.auto_approve}
              onChange={(e) => setNewInvite((v) => ({ ...v, auto_approve: e.target.checked }))}
              className="accent-[#E46525]"
            />
            <span>持码免审直通</span>
          </label>
          <Button type="submit" icon={<Plus size={14} />} className="h-11">
            新建邀请码
          </Button>
        </form>

        {invites.length > 0 && (
          <div className="divide-y divide-border-secondary border border-border-secondary rounded-xl overflow-hidden text-xs">
            {invites.map((inv) => (
              <div key={inv.id} className="flex items-center justify-between px-4 py-2.5 bg-background-primary/60">
                <div className="flex items-center gap-3 flex-wrap">
                  <span className="font-mono font-bold text-brand-600 text-sm">{inv.code}</span>
                  <span className="text-foreground-primary">{inv.label || '未命名批次'}</span>
                  <span className="text-foreground-tertiary">
                    已用 {inv.used_count} / {inv.max_uses || '不限'}
                  </span>
                  {inv.auto_approve && (
                    <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                      免审直通
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={async () => {
                      await updateAdminInviteCode(inv.id, { is_active: !inv.is_active });
                      const res = await listAdminInviteCodes();
                      setInvites(res.data?.invite_codes || []);
                    }}
                    className={`px-2.5 py-1 rounded-full border ${
                      inv.is_active
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : 'bg-stone-100 text-stone-500 border-stone-200'
                    }`}
                  >
                    {inv.is_active ? '启用中' : '已停用'}
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await deleteAdminInviteCode(inv.id);
                      const res = await listAdminInviteCodes();
                      setInvites(res.data?.invite_codes || []);
                    }}
                    className="p-1.5 text-foreground-tertiary hover:text-red-500"
                    title="删除"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* SQL 管理员账号列表 */}
      {currentAdmin?.role === 'super_admin' && (
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground-primary">
            <Users size={16} className="text-brand-500" />
            <span>管理员账号管理（SQL 存储）</span>
          </div>

          <form onSubmit={handleCreateAdmin} className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 items-end">
            <Input
              label="登录用户名"
              placeholder="如：reviewer"
              value={newAdmin.username}
              onChange={(e) => setNewAdmin((a) => ({ ...a, username: e.target.value }))}
              required
            />
            <Input
              label="显示名称"
              placeholder="如：教务审核员"
              value={newAdmin.display_name}
              onChange={(e) => setNewAdmin((a) => ({ ...a, display_name: e.target.value }))}
            />
            <Input
              label="初始密码"
              type="password"
              placeholder="至少 6 位"
              value={newAdmin.password}
              onChange={(e) => setNewAdmin((a) => ({ ...a, password: e.target.value }))}
              required
            />
            <Button type="submit" icon={<Plus size={14} />} className="h-11">
              添加管理员
            </Button>
          </form>

          <div className="divide-y divide-border-secondary border border-border-secondary rounded-xl overflow-hidden text-xs">
            {admins.map((a) => (
              <div key={a.id} className="flex items-center justify-between px-4 py-2.5 bg-background-primary/60">
                <div className="flex items-center gap-3">
                  <span className="font-semibold text-foreground-primary">{a.display_name}</span>
                  <span className="font-mono text-foreground-tertiary">@{a.username}</span>
                  <span className="px-2 py-0.5 rounded-full bg-brand-pale text-brand-ink border border-brand-border">
                    {a.role === 'super_admin' ? '超级管理员' : '运营管理员'}
                  </span>
                </div>
                {a.id !== currentAdmin.id && (
                  <button
                    type="button"
                    onClick={async () => {
                      await updateAdminAccount(a.id, { is_active: !a.is_active });
                      const res = await listAdminAccounts();
                      setAdmins(res.data?.admins || []);
                    }}
                    className={`px-2.5 py-1 rounded-full border ${
                      a.is_active
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : 'bg-stone-100 text-stone-500 border-stone-200'
                    }`}
                  >
                    {a.is_active ? '正常' : '已停用'}
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
