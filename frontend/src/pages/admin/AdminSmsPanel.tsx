import React, { useEffect, useState } from 'react';
import { MessageSquare, Send, Save, CheckCircle2, AlertTriangle, Info } from 'lucide-react';
import {
  getAdminPlatformSettings,
  sendAdminTestSms,
  updateAdminPlatformSettings,
  type PlatformAdminSettings,
} from '@/api/platform';
import { Button, Input } from '@/components/shared';

interface AdminSmsPanelProps {
  onNotify: (msg: string, type?: 'success' | 'error') => void;
}

export const AdminSmsPanel: React.FC<AdminSmsPanelProps> = ({ onNotify }) => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [settings, setSettings] = useState<PlatformAdminSettings | null>(null);

  const [form, setForm] = useState({
    sms_enabled: false,
    auth_mode: 'password_only' as 'password_only' | 'sms_only' | 'sms_or_password',
    sms_provider: 'aliyun_dypnsapi' as 'aliyun_dysmsapi' | 'aliyun_dypnsapi',
    sms_access_key_id: '',
    sms_access_key_secret: '',
    sms_sign_name: '',
    sms_template_code: '',
    sms_template_param: '',
    sms_endpoint: '',
    sms_region_id: '',
    sms_scheme_name: '',
    sms_country_code: '',
    sms_out_id: '',
    sms_up_extend_code: '',
    sms_extra_params_json: '',
    sms_code_ttl_seconds: 300,
    sms_cooldown_seconds: 60,
    sms_daily_limit_per_phone: 10,
  });

  // Test SMS state
  const [testPhone, setTestPhone] = useState('');
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; text: string; detail?: unknown } | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await getAdminPlatformSettings();
      const s = res.data;
      if (s) {
        setSettings(s);
        setForm({
          sms_enabled: s.sms_enabled,
          auth_mode: s.auth_mode,
          sms_provider: s.sms_provider,
          sms_access_key_id: s.sms_access_key_id || '',
          sms_access_key_secret: '',
          sms_sign_name: s.sms_sign_name || '',
          sms_template_code: s.sms_template_code || '',
          sms_template_param: s.sms_template_param || '',
          sms_endpoint: s.sms_endpoint || '',
          sms_region_id: s.sms_region_id || '',
          sms_scheme_name: s.sms_scheme_name || '',
          sms_country_code: s.sms_country_code || '',
          sms_out_id: s.sms_out_id || '',
          sms_up_extend_code: s.sms_up_extend_code || '',
          sms_extra_params_json: s.sms_extra_params_json || '',
          sms_code_ttl_seconds: s.sms_code_ttl_seconds,
          sms_cooldown_seconds: s.sms_cooldown_seconds,
          sms_daily_limit_per_phone: s.sms_daily_limit_per_phone,
        });
      }
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '加载短信配置失败', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const currentDefaults = settings?.sms_all_defaults?.[form.sms_provider] || {
    endpoint: form.sms_provider === 'aliyun_dypnsapi' ? 'dypnsapi.aliyuncs.com' : 'dysmsapi.aliyuncs.com',
    region_id: 'cn-hangzhou',
    sign_name: form.sms_provider === 'aliyun_dypnsapi' ? '速通互联验证码' : '阿里云短信测试',
    template_code: form.sms_provider === 'aliyun_dypnsapi' ? '100001' : 'SMS_154950909',
    template_param: form.sms_provider === 'aliyun_dypnsapi' ? '{"code":"##code##","min":"5"}' : '{"code":"${code}"}',
    country_code: '86',
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        sms_enabled: form.sms_enabled,
        auth_mode: form.sms_enabled && form.auth_mode === 'password_only' ? 'sms_or_password' : form.auth_mode,
        sms_provider: form.sms_provider,
        sms_access_key_id: form.sms_access_key_id.trim(),
        sms_sign_name: form.sms_sign_name.trim(),
        sms_template_code: form.sms_template_code.trim(),
        sms_template_param: form.sms_template_param.trim(),
        sms_endpoint: form.sms_endpoint.trim(),
        sms_region_id: form.sms_region_id.trim(),
        sms_scheme_name: form.sms_scheme_name.trim(),
        sms_country_code: form.sms_country_code.trim(),
        sms_out_id: form.sms_out_id.trim(),
        sms_up_extend_code: form.sms_up_extend_code.trim(),
        sms_extra_params_json: form.sms_extra_params_json.trim(),
        sms_code_ttl_seconds: Number(form.sms_code_ttl_seconds) || 300,
        sms_cooldown_seconds: Number(form.sms_cooldown_seconds) || 60,
        sms_daily_limit_per_phone: Number(form.sms_daily_limit_per_phone) || 10,
      };
      if (form.sms_access_key_secret.trim()) {
        payload.sms_access_key_secret = form.sms_access_key_secret.trim();
      }
      const res = await updateAdminPlatformSettings(payload);
      if (res.data) {
        setSettings(res.data);
        setForm((prev) => ({
          ...prev,
          auth_mode: res.data!.auth_mode,
          sms_access_key_secret: '',
        }));
      }
      onNotify('阿里云短信配置已存入 SQL 并立即生效（无需重启）', 'success');
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '保存失败', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleTestSms = async () => {
    if (!testPhone.trim()) {
      onNotify('请输入用于接收测试短信的 11 位手机号', 'error');
      return;
    }
    setTesting(true);
    setTestResult(null);
    try {
      const res = await sendAdminTestSms(testPhone.trim(), {
        sms_provider: form.sms_provider,
        sms_access_key_id: form.sms_access_key_id.trim() || undefined,
        sms_access_key_secret: form.sms_access_key_secret.trim() || undefined,
        sms_sign_name: form.sms_sign_name.trim(),
        sms_template_code: form.sms_template_code.trim(),
        sms_template_param: form.sms_template_param.trim(),
        sms_endpoint: form.sms_endpoint.trim(),
        sms_region_id: form.sms_region_id.trim(),
        sms_scheme_name: form.sms_scheme_name.trim(),
        sms_country_code: form.sms_country_code.trim(),
        sms_out_id: form.sms_out_id.trim(),
        sms_up_extend_code: form.sms_up_extend_code.trim(),
        sms_extra_params_json: form.sms_extra_params_json.trim(),
      });
      setTestResult({
        ok: true,
        text: res.message || '测试短信已下发，请查收手机短信',
        detail: res.data,
      });
    } catch (err: any) {
      setTestResult({
        ok: false,
        text: err?.response?.data?.error?.message || '发送失败，请检查阿里云密钥与签名模板',
        detail: err?.response?.data?.error?.diagnostic,
      });
    } finally {
      setTesting(false);
    }
  };

  if (loading) {
    return <div className="py-12 text-center text-sm text-foreground-secondary">加载阿里云短信配置...</div>;
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-xl font-bold text-foreground-primary">阿里云短信服务配置（SQL 热生效）</h2>
        <p className="text-xs text-foreground-secondary mt-1">
          兼容阿里云标准短信服务（Dysmsapi · SendSms）与号码认证短信服务（Dypnsapi · SendSmsVerifyCode）。SignName、TemplateCode、TemplateParam 等字段留空时将自动应用对应默认值。
        </p>
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        {/* 总开关与模式 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-border-secondary">
            <div>
              <div className="text-sm font-semibold text-foreground-primary">启用前端短信验证码</div>
              <div className="text-xs text-foreground-tertiary mt-0.5">
                开启后，教师认证入驻和登录界面将实时显示「获取验证码」，无需重启后端。
              </div>
            </div>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={form.sms_enabled}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setForm((f) => ({
                    ...f,
                    sms_enabled: checked,
                    auth_mode: checked && f.auth_mode === 'password_only' ? 'sms_or_password' : f.auth_mode,
                  }));
                }}
                className="w-5 h-5 accent-[#E46525]"
              />
              <span className="text-sm font-medium text-foreground-primary">
                {form.sms_enabled ? '已开启' : '未开启（密码登录）'}
              </span>
            </label>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-foreground-primary mb-1.5">阿里云接口协议</label>
              <select
                value={form.sms_provider}
                onChange={(e) => {
                  const nextProvider = e.target.value as 'aliyun_dysmsapi' | 'aliyun_dypnsapi';
                  setForm((f) => ({
                    ...f,
                    sms_provider: nextProvider,
                    sms_endpoint:
                      f.sms_endpoint === 'dysmsapi.aliyuncs.com' || f.sms_endpoint === 'dypnsapi.aliyuncs.com'
                        ? ''
                        : f.sms_endpoint,
                  }));
                }}
                className="w-full h-11 px-3.5 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary focus:outline-none focus:border-brand-400"
              >
                <option value="aliyun_dypnsapi">号码认证服务 Dypnsapi（推荐 · SendSmsVerifyCode，支持速通互联/100001）</option>
                <option value="aliyun_dysmsapi">标准短信服务 Dysmsapi（SendSms，自有已报备签名模板）</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-foreground-primary mb-1.5">教师认证与登录方式</label>
              <select
                value={form.auth_mode}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    auth_mode: e.target.value as 'password_only' | 'sms_only' | 'sms_or_password',
                  }))
                }
                disabled={!form.sms_enabled}
                className="w-full h-11 px-3.5 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary disabled:opacity-50 focus:outline-none focus:border-brand-400"
              >
                <option value="sms_or_password">短信认证 + 支持密码登录（推荐）</option>
                <option value="sms_only">仅短信验证码登录（免记密码）</option>
                <option value="password_only">仅手机号 + 密码登录</option>
              </select>
            </div>
          </div>
        </div>

        {/* 核心凭证与模板参数 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground-primary">
            <MessageSquare size={16} className="text-brand-500" />
            <span>核心密钥与模板参数（必填 AccessKey，其余留空使用默认值）</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="AccessKey ID（AppID / Key ID）"
              placeholder="输入阿里云 RAM AccessKey ID"
              value={form.sms_access_key_id}
              onChange={(e) => setForm((f) => ({ ...f, sms_access_key_id: e.target.value }))}
            />
            <Input
              label="AccessKey Secret（Key Secret）"
              type="password"
              placeholder={
                settings?.sms_access_key_secret_configured
                  ? `已保存密钥（长度 ${settings.sms_access_key_secret_length}，留空保持不变）`
                  : '输入阿里云 RAM AccessKey Secret'
              }
              value={form.sms_access_key_secret}
              onChange={(e) => setForm((f) => ({ ...f, sms_access_key_secret: e.target.value }))}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="SignName（短信签名）"
              placeholder={`留空默认：${currentDefaults.sign_name}`}
              hint={`当前留空默认值：${currentDefaults.sign_name}`}
              value={form.sms_sign_name}
              onChange={(e) => setForm((f) => ({ ...f, sms_sign_name: e.target.value }))}
            />
            <Input
              label="TemplateCode（短信模板编码）"
              placeholder={`留空默认：${currentDefaults.template_code}`}
              hint={`当前留空默认值：${currentDefaults.template_code}`}
              value={form.sms_template_code}
              onChange={(e) => setForm((f) => ({ ...f, sms_template_code: e.target.value }))}
            />
          </div>

          <Input
            label="TemplateParam（模板参数 JSON 模板）"
            placeholder={`留空默认：${currentDefaults.template_param}`}
            hint="支持 ${code}（6位验证码）和 ${min}（有效分钟数）占位符自动替换，留空自动应用默认值。"
            value={form.sms_template_param}
            onChange={(e) => setForm((f) => ({ ...f, sms_template_param: e.target.value }))}
          />
        </div>

        {/* 额外扩展信息与风控 */}
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground-primary">
            <Info size={16} className="text-brand-500" />
            <span>其他额外参数与发送频控（可选）</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Input
              label="Endpoint（接入域名）"
              placeholder={`留空默认：${currentDefaults.endpoint}`}
              value={form.sms_endpoint}
              onChange={(e) => setForm((f) => ({ ...f, sms_endpoint: e.target.value }))}
            />
            <Input
              label="RegionId"
              placeholder={`留空默认：${currentDefaults.region_id}`}
              value={form.sms_region_id}
              onChange={(e) => setForm((f) => ({ ...f, sms_region_id: e.target.value }))}
            />
            <Input
              label="CountryCode（国家码）"
              placeholder={`留空默认：${currentDefaults.country_code}`}
              value={form.sms_country_code}
              onChange={(e) => setForm((f) => ({ ...f, sms_country_code: e.target.value }))}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Input
              label="SchemeName（号码认证方案名）"
              placeholder="仅 Dypnsapi 可选，留空走默认方案"
              value={form.sms_scheme_name}
              onChange={(e) => setForm((f) => ({ ...f, sms_scheme_name: e.target.value }))}
            />
            <Input
              label="OutId（外部流水扩展字段）"
              placeholder="选填"
              value={form.sms_out_id}
              onChange={(e) => setForm((f) => ({ ...f, sms_out_id: e.target.value }))}
            />
            <Input
              label="SmsUpExtendCode（上行扩展码）"
              placeholder="选填"
              value={form.sms_up_extend_code}
              onChange={(e) => setForm((f) => ({ ...f, sms_up_extend_code: e.target.value }))}
            />
          </div>

          <Input
            label="额外扩展参数 JSON（可选透传）"
            placeholder='例如：{"ReturnVerifyCode":"true"}'
            hint="如有阿里云其他附加参数，可填合法 JSON 对象，系统会自动透传给接口。"
            value={form.sms_extra_params_json}
            onChange={(e) => setForm((f) => ({ ...f, sms_extra_params_json: e.target.value }))}
          />

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2 border-t border-border-secondary">
            <Input
              label="验证码有效期（秒）"
              type="number"
              min={60}
              max={1800}
              value={form.sms_code_ttl_seconds}
              onChange={(e) => setForm((f) => ({ ...f, sms_code_ttl_seconds: Number(e.target.value) }))}
            />
            <Input
              label="重发冷却间隔（秒）"
              type="number"
              min={15}
              max={600}
              value={form.sms_cooldown_seconds}
              onChange={(e) => setForm((f) => ({ ...f, sms_cooldown_seconds: Number(e.target.value) }))}
            />
            <Input
              label="单手机号每日发送上限"
              type="number"
              min={1}
              max={200}
              value={form.sms_daily_limit_per_phone}
              onChange={(e) => setForm((f) => ({ ...f, sms_daily_limit_per_phone: Number(e.target.value) }))}
            />
          </div>

          <div className="flex justify-end pt-2">
            <Button type="submit" loading={saving} icon={<Save size={15} />}>
              保存短信配置（SQL 实时生效）
            </Button>
          </div>
        </div>
      </form>

      {/* 在线测试短信卡片 */}
      <div className="rounded-2xl bg-brand-pale/60 border border-brand-border p-5 space-y-3">
        <div className="text-sm font-semibold text-brand-ink">在线发信连通性测试</div>
        <p className="text-xs text-foreground-secondary">
          直接使用上方表单当前参数（未保存也可测）发送一条 6 位测试验证码，实时查看阿里云回执 `Code` 与 `RequestId`。
        </p>
        <div className="flex flex-col sm:flex-row gap-2.5">
          <input
            type="tel"
            maxLength={11}
            placeholder="输入接收测试短信的 11 位手机号"
            value={testPhone}
            onChange={(e) => setTestPhone(e.target.value.replace(/\D/g, '').slice(0, 11))}
            className="flex-1 h-10 px-4 rounded-xl border border-brand-border bg-background-elevated text-sm text-foreground-primary focus:outline-none focus:border-brand-500"
          />
          <Button type="button" onClick={handleTestSms} loading={testing} icon={<Send size={14} />}>
            发送测试短信
          </Button>
        </div>

        {testResult && (
          <div
            className={`p-3.5 rounded-xl border text-xs space-y-1.5 ${
              testResult.ok
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-300'
                : 'bg-red-50 border-red-200 text-red-700 dark:bg-red-950/30 dark:text-red-300'
            }`}
          >
            <div className="flex items-center gap-1.5 font-semibold">
              {testResult.ok ? <CheckCircle2 size={14} /> : <AlertTriangle size={14} />}
              <span>{testResult.text}</span>
            </div>
            {testResult.detail !== undefined && testResult.detail !== null && (
              <pre className="text-[11px] opacity-85 overflow-x-auto whitespace-pre-wrap">
                {JSON.stringify(testResult.detail, null, 2)}
              </pre>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
