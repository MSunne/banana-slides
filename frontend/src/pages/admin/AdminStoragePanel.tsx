import React, { useEffect, useState } from 'react';
import {
  HardDrive,
  Save,
  TestTube2,
  Trash2,
  CheckCircle2,
  AlertCircle,
  ShieldCheck,
  Clock,
} from 'lucide-react';
import {
  getAdminPlatformSettings,
  testAdminStorage,
  triggerAdminRetentionCleanup,
  updateAdminPlatformSettings,
  type PlatformAdminSettings,
} from '@/api/platform';
import { Button, Input } from '@/components/shared';

interface Props {
  onNotify: (msg: string, type?: 'success' | 'error') => void;
}

export const AdminStoragePanel: React.FC<Props> = ({ onNotify }) => {
  const [settings, setSettings] = useState<PlatformAdminSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [cleaning, setCleaning] = useState(false);

  const [storageProvider, setStorageProvider] = useState<'qiniu' | 'local'>('qiniu');
  const [endpoint, setEndpoint] = useState('https://s3.cn-south-1.qiniucs.com');
  const [uploadUrl, setUploadUrl] = useState('');
  const [publicDomain, setPublicDomain] = useState('https://edoss.sunne.xyz');
  const [useHttps, setUseHttps] = useState(true);
  const [accessKey, setAccessKey] = useState('');
  const [secretKey, setSecretKey] = useState('');
  const [bucket, setBucket] = useState('udk');
  const [prefix, setPrefix] = useState('lxx-ppt');
  const [bucketAccess, setBucketAccess] = useState<'public' | 'private'>('public');
  const [retentionDays, setRetentionDays] = useState(14);

  const [testResult, setTestResult] = useState<{ ok: boolean; message: string; detail?: Record<string, unknown> } | null>(null);
  const [cleanupResult, setCleanupResult] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        const res = await getAdminPlatformSettings();
        const s = res.data;
        if (s) {
          setSettings(s);
          setStorageProvider(s.storage_provider || 'qiniu');
          setEndpoint(s.qiniu_endpoint || 'https://s3.cn-south-1.qiniucs.com');
          setUploadUrl(s.qiniu_upload_url || '');
          setPublicDomain(s.qiniu_public_domain || 'https://edoss.sunne.xyz');
          setUseHttps(s.qiniu_use_https !== false);
          setAccessKey(s.qiniu_access_key || '');
          setBucket(s.qiniu_bucket || 'udk');
          setPrefix(s.qiniu_prefix ?? 'lxx-ppt');
          setBucketAccess(s.qiniu_bucket_access || 'public');
          setRetentionDays(s.file_retention_days || 14);
        }
      } catch {
        onNotify('加载对象存储配置失败', 'error');
      } finally {
        setLoading(false);
      }
    })();
  }, [onNotify]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        storage_provider: storageProvider,
        qiniu_endpoint: endpoint.trim(),
        qiniu_upload_url: uploadUrl.trim(),
        qiniu_public_domain: publicDomain.trim(),
        qiniu_use_https: useHttps,
        qiniu_access_key: accessKey.trim(),
        qiniu_bucket: bucket.trim(),
        qiniu_prefix: prefix.trim().replace(/^\/+|\/+$/g, ''),
        qiniu_bucket_access: bucketAccess,
        file_retention_days: Math.max(1, Math.min(365, Number(retentionDays) || 14)),
      };
      if (secretKey.trim()) {
        payload.qiniu_secret_key = secretKey.trim();
      }
      const res = await updateAdminPlatformSettings(payload);
      if (res.data) {
        setSettings(res.data);
        setSecretKey('');
      }
      onNotify('对象存储配置已保存到 SQL 并实时热生效', 'success');
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '保存配置失败', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const override: Record<string, unknown> = {
        qiniu_endpoint: endpoint.trim(),
        qiniu_upload_url: uploadUrl.trim(),
        qiniu_public_domain: publicDomain.trim(),
        qiniu_use_https: useHttps,
        qiniu_access_key: accessKey.trim(),
        qiniu_bucket: bucket.trim(),
        qiniu_prefix: prefix.trim().replace(/^\/+|\/+$/g, ''),
        qiniu_bucket_access: bucketAccess,
        file_retention_days: Number(retentionDays) || 14,
      };
      if (secretKey.trim()) {
        override.qiniu_secret_key = secretKey.trim();
      }
      const res = await testAdminStorage(override);
      setTestResult({
        ok: true,
        message: res.message || '七牛云连通性测试通过',
        detail: res.data,
      });
      onNotify('七牛云连通性测试通过', 'success');
    } catch (err: any) {
      const msg = err?.response?.data?.error?.message || err?.message || '七牛云测试失败';
      setTestResult({
        ok: false,
        message: msg,
        detail: err?.response?.data?.error?.diagnostic,
      });
      onNotify(msg, 'error');
    } finally {
      setTesting(false);
    }
  };

  const handleCleanup = async () => {
    setCleaning(true);
    setCleanupResult(null);
    try {
      const res = await triggerAdminRetentionCleanup();
      setCleanupResult(res.data || {});
      onNotify('过期课件与云端对象清扫完成', 'success');
    } catch (err: any) {
      onNotify(err?.response?.data?.error?.message || '清扫失败', 'error');
    } finally {
      setCleaning(false);
    }
  };

  if (loading) {
    return (
      <div className="py-16 flex justify-center">
        <div className="w-7 h-7 rounded-full border-2 border-brand-200 border-t-brand-500 animate-spin" />
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-xl font-bold text-foreground-primary">对象存储（七牛云直传 / CDN 加速）</h2>
        <p className="text-xs text-foreground-secondary mt-1">
          启用七牛云后，教师上传文档/模板/素材直接由浏览器传至七牛边缘节点，预览图与 PPTX/PDF/视频下载直接走 CDN 加速域名，不占用应用服务器带宽与持久磁盘；业务文件自动配置 {retentionDays} 天生命周期到期删除。
        </p>
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        <div className="rounded-2xl bg-background-elevated border border-border-primary p-5 space-y-5 shadow-warm">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-border-secondary">
            <div className="flex items-center gap-2 text-sm font-semibold text-foreground-primary">
              <HardDrive size={16} className="text-brand-500" />
              <span>存储驱动与七牛云参数</span>
            </div>
            <div className="flex items-center gap-2">
              {(['qiniu', 'local'] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setStorageProvider(mode)}
                  className={`px-3.5 py-1.5 rounded-full text-xs font-medium border transition-all ${
                    storageProvider === mode
                      ? 'bg-brand-500 text-white border-brand-500 shadow-sm'
                      : 'bg-background-secondary text-foreground-secondary border-border-primary hover:border-brand-border'
                  }`}
                >
                  {mode === 'qiniu' ? '七牛云对象存储（推荐）' : '本地磁盘（仅开发/离线）'}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="访问站点（Endpoint）"
              placeholder="https://s3.cn-south-1.qiniucs.com"
              hint={`自动匹配直传节点：${settings?.qiniu_effective_upload_url || 'https://upload-z2.qiniup.com'}`}
              value={endpoint}
              onChange={(e) => setEndpoint(e.target.value)}
            />
            <Input
              label="自定义加速域名"
              placeholder="https://edoss.sunne.xyz"
              hint="浏览器预览图片与下载导出文件将直接访问该域名"
              value={publicDomain}
              onChange={(e) => setPublicDomain(e.target.value)}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="AccessKey"
              placeholder="请输入七牛云 AccessKey"
              value={accessKey}
              onChange={(e) => setAccessKey(e.target.value)}
            />
            <Input
              label="SecretKey"
              type="password"
              placeholder={
                settings?.qiniu_secret_key_configured
                  ? `已保存（长度 ${settings.qiniu_secret_key_length} 位），留空保持不变`
                  : '请输入七牛云 SecretKey'
              }
              value={secretKey}
              onChange={(e) => setSecretKey(e.target.value)}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Input
              label="桶名称（Bucket）"
              placeholder="udk"
              value={bucket}
              onChange={(e) => setBucket(e.target.value)}
            />
            <Input
              label="对象前缀（Prefix）"
              placeholder="lxx-ppt"
              hint="请与同桶其他项目（如 xinghuo）使用不同前缀以完全隔离"
              value={prefix}
              onChange={(e) => setPrefix(e.target.value)}
            />
            <Input
              label="直传上传域名（选填）"
              placeholder="留空按区域自动选择"
              hint="华南区默认 https://upload-z2.qiniup.com"
              value={uploadUrl}
              onChange={(e) => setUploadUrl(e.target.value)}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1">
            <div>
              <label className="block text-sm font-medium text-foreground-primary mb-2">是否 HTTPS</label>
              <div className="flex items-center gap-4 pt-1">
                <label className="inline-flex items-center gap-1.5 text-sm cursor-pointer">
                  <input
                    type="radio"
                    checked={useHttps}
                    onChange={() => setUseHttps(true)}
                    className="accent-[#E46525]"
                  />
                  <span>是</span>
                </label>
                <label className="inline-flex items-center gap-1.5 text-sm cursor-pointer">
                  <input
                    type="radio"
                    checked={!useHttps}
                    onChange={() => setUseHttps(false)}
                    className="accent-[#E46525]"
                  />
                  <span>否</span>
                </label>
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-foreground-primary mb-2">桶权限类型</label>
              <div className="flex items-center gap-4 pt-1">
                {(['public', 'private'] as const).map((acc) => (
                  <label key={acc} className="inline-flex items-center gap-1.5 text-sm cursor-pointer">
                    <input
                      type="radio"
                      checked={bucketAccess === acc}
                      onChange={() => setBucketAccess(acc)}
                      className="accent-[#E46525]"
                    />
                    <span>{acc === 'public' ? 'public（公开读）' : 'private（私有签名）'}</span>
                  </label>
                ))}
              </div>
            </div>

            <Input
              label="文件自动保留天数"
              type="number"
              min={1}
              max={365}
              hint="默认 14 天（两周）；通过七牛单对象 deleteAfterDays 自动销毁，不影响同桶其他前缀"
              value={retentionDays}
              onChange={(e) => setRetentionDays(Number(e.target.value))}
            />
          </div>

          <div className="rounded-xl bg-brand-pale/60 border border-brand-border px-4 py-3 text-xs text-brand-ink flex items-start gap-2.5">
            <ShieldCheck size={16} className="text-brand-600 flex-shrink-0 mt-0.5" />
            <div className="space-y-1 leading-relaxed">
              <p className="font-medium">同桶前缀隔离与 14 天生命周期说明</p>
              <p>
                本平台所有课件图片、参考文档、导出 PPTX/PDF/视频均存储在 <code className="font-mono">{prefix || 'lxx-ppt'}/</code> 前缀下，上传凭证自动附带{' '}
                <code className="font-mono">deleteAfterDays={retentionDays}</code>，到期由七牛云自动删除，不会影响同桶内其他项目前缀；教师个人头像与品牌 Logo 默认永久保留。
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                loading={testing}
                onClick={handleTest}
                icon={<TestTube2 size={15} />}
              >
                测试七牛云连通性
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                loading={cleaning}
                onClick={handleCleanup}
                icon={<Trash2 size={14} />}
              >
                立即清理已过期项目
              </Button>
            </div>
            <Button type="submit" loading={saving} icon={<Save size={15} />}>
              保存对象存储配置（SQL 热生效）
            </Button>
          </div>

          {testResult && (
            <div
              className={`rounded-xl px-4 py-3 text-xs border flex items-start gap-2.5 ${
                testResult.ok
                  ? 'bg-emerald-50 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-900/60 text-emerald-800 dark:text-emerald-300'
                  : 'bg-red-50 dark:bg-red-950/30 border-red-200 dark:border-red-900/60 text-red-700 dark:text-red-300'
              }`}
            >
              {testResult.ok ? (
                <CheckCircle2 size={16} className="flex-shrink-0 mt-0.5" />
              ) : (
                <AlertCircle size={16} className="flex-shrink-0 mt-0.5" />
              )}
              <div className="space-y-1">
                <div className="font-medium">{testResult.message}</div>
                {testResult.detail && (
                  <pre className="text-[11px] opacity-85 whitespace-pre-wrap break-all font-mono">
                    {JSON.stringify(testResult.detail, null, 2)}
                  </pre>
                )}
              </div>
            </div>
          )}

          {cleanupResult && (
            <div className="rounded-xl px-4 py-3 text-xs border bg-background-secondary border-border-primary text-foreground-secondary flex items-start gap-2.5">
              <Clock size={15} className="text-brand-500 flex-shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div className="font-medium text-foreground-primary">本次过期清理结果</div>
                <pre className="text-[11px] whitespace-pre-wrap font-mono">
                  {JSON.stringify(cleanupResult, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </div>
      </form>
    </div>
  );
};
