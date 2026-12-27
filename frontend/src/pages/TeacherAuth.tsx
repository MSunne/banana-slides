import React, { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Check,
  CheckCircle2,
  Upload,
  ShieldCheck,
  ArrowRight,
  Lock,
  Smartphone,
  School,
  User as UserIcon,
  KeyRound,
  FileText,
} from 'lucide-react';
import { useAuthStore } from '@/store/useAuthStore';
import {
  getPublicLegal,
  loginTeacher,
  registerTeacher,
  sendAuthSms,
  uploadTeacherAvatar,
  type LegalDocuments,
} from '@/api/platform';
import {
  BrandLockup,
  Button,
  Footer,
  Markdown,
  Modal,
  PRESET_AVATAR_STYLES,
  TeacherAvatar,
} from '@/components/shared';
import { cn } from '@/utils';

const STAGES = ['小学', '初中', '高中', '大学/高职', '教研/培训', '其他'];

const VALUE_PILLARS = [
  {
    num: '01',
    title: '教案直出课堂脉络',
    desc: '输入课题、粘贴提纲或导入 PDF / Word 讲义，自动梳理导入、新授、例题与总结的完整结构。',
  },
  {
    num: '02',
    title: '顺着教学节奏微调',
    desc: '哪页需要拆细讲解、增加板书图示或补充变式题，直接按页调整，整套版式始终保持统一。',
  },
  {
    num: '03',
    title: '走上讲台直接可用',
    desc: '导出可编辑 PPTX、课堂讲义 PDF 或带字幕旁白的微课视频，兼容教室 PowerPoint 与 WPS。',
  },
];

export const TeacherAuth: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const fromPath = (location.state as { from?: string } | null)?.from || '/';

  const { bootstrap, bootstrapLoaded, teacher, teacherChecked, loadBootstrap, refreshTeacher, setTeacherSession } =
    useAuthStore();

  const [mode, setMode] = useState<'register' | 'login'>('register');
  const [loginMethod, setLoginMethod] = useState<'password' | 'sms'>('password');

  // Shared fields
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [smsCode, setSmsCode] = useState('');

  // Onboarding certification fields
  const [name, setName] = useState('');
  const [school, setSchool] = useState('');
  const [stage, setStage] = useState('');
  const [subject, setSubject] = useState('');
  const [avatarUrl, setAvatarUrl] = useState('preset:warm-book');
  const [inviteCode, setInviteCode] = useState('');
  const [agreedTerms, setAgreedTerms] = useState(false);

  // UI states
  const [submitting, setSubmitting] = useState(false);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [smsSending, setSmsSending] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [errorMsg, setErrorMsg] = useState('');
  const [infoMsg, setInfoMsg] = useState('');
  const avatarInputRef = useRef<HTMLInputElement>(null);

  // Legal modal
  const [legalModal, setLegalModal] = useState<'terms' | 'privacy' | null>(null);
  const [legalDocs, setLegalDocs] = useState<LegalDocuments | null>(null);

  useEffect(() => {
    if (!bootstrapLoaded) loadBootstrap();
    if (!teacherChecked) refreshTeacher();
  }, [bootstrapLoaded, teacherChecked, loadBootstrap, refreshTeacher]);

  // 已登录教师自动进入主流程
  useEffect(() => {
    if (teacherChecked && teacher) {
      navigate(fromPath === '/auth' ? '/' : fromPath, { replace: true });
    }
  }, [teacherChecked, teacher, navigate, fromPath]);

  // 根据后端 SQL 实时策略调整默认登录方式
  useEffect(() => {
    if (!bootstrap) return;
    if (bootstrap.auth_mode === 'sms_only') {
      setLoginMethod('sms');
    } else if (bootstrap.auth_mode === 'password_only') {
      setLoginMethod('password');
    }
    if (!bootstrap.allow_registration) {
      setMode('login');
    }
  }, [bootstrap]);

  // 短信倒计时
  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setInterval(() => {
      setCooldown((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => clearInterval(timer);
  }, [cooldown]);

  const smsEnabled = Boolean(bootstrap?.sms_enabled);
  const authMode = bootstrap?.auth_mode || 'password_only';
  const requireSmsOnRegister = smsEnabled && (authMode === 'sms_only' || authMode === 'sms_or_password');
  const requirePasswordOnRegister = !smsEnabled || authMode === 'password_only';
  const showPasswordOnRegister = authMode !== 'sms_only';

  const openLegalModal = async (tab: 'terms' | 'privacy') => {
    setLegalModal(tab);
    if (!legalDocs) {
      try {
        const res = await getPublicLegal();
        if (res.data) setLegalDocs(res.data);
      } catch {
        // ignore
      }
    }
  };

  const handleSendSms = async () => {
    setErrorMsg('');
    setInfoMsg('');
    const clean = phone.trim();
    if (!/^1[3-9]\d{9}$/.test(clean)) {
      setErrorMsg('请先输入正确的 11 位手机号码');
      return;
    }
    setSmsSending(true);
    try {
      const res = await sendAuthSms(clean, mode);
      setCooldown(res.data?.cooldown_seconds || 60);
      setInfoMsg('验证码已发送至您的手机，请注意查收');
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.error?.message || '验证码发送失败，请稍后重试');
    } finally {
      setSmsSending(false);
    }
  };

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingAvatar(true);
    setErrorMsg('');
    try {
      const res = await uploadTeacherAvatar(file);
      if (res.data?.avatar_url) {
        setAvatarUrl(res.data.avatar_url);
      }
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.error?.message || '头像上传失败，请更换 PNG/JPG/WEBP 图片');
    } finally {
      setUploadingAvatar(false);
      e.target.value = '';
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setInfoMsg('');

    const cleanPhone = phone.trim();
    if (!/^1[3-9]\d{9}$/.test(cleanPhone)) {
      setErrorMsg('请输入正确的 11 位手机号码');
      return;
    }

    setSubmitting(true);
    try {
      if (mode === 'register') {
        if (!name.trim() || name.trim().length < 2) {
          setErrorMsg('请填写您的真实姓名（至少 2 个字）');
          return;
        }
        if (!school.trim() || school.trim().length < 2) {
          setErrorMsg('请填写所在学校或教研单位名称');
          return;
        }
        if (requireSmsOnRegister && !smsCode.trim()) {
          setErrorMsg('请输入手机收到的短信验证码');
          return;
        }
        if (requirePasswordOnRegister && password.trim().length < 6) {
          setErrorMsg('请设置至少 6 位登录密码');
          return;
        }
        if (bootstrap?.require_invite_code && !inviteCode.trim()) {
          setErrorMsg('当前需要填写邀请码方可完成入驻');
          return;
        }
        if (!agreedTerms) {
          setErrorMsg('请先阅读并勾选同意《用户服务协议》与《个人信息与隐私保护政策》');
          return;
        }

        const res = await registerTeacher({
          phone: cleanPhone,
          name: name.trim(),
          school: school.trim(),
          stage,
          subject: subject.trim(),
          avatar_url: avatarUrl,
          password: password.trim() || undefined,
          sms_code: smsCode.trim() || undefined,
          invite_code: inviteCode.trim() || undefined,
          agreed_terms: agreedTerms,
        });

        if (res.data?.teacher) {
          setTeacherSession(res.data.teacher, res.data.quota);
          navigate(fromPath === '/auth' ? '/' : fromPath, { replace: true });
        }
      } else {
        const useSms = authMode === 'sms_only' || (smsEnabled && loginMethod === 'sms');
        if (useSms && !smsCode.trim()) {
          setErrorMsg('请输入短信验证码');
          return;
        }
        if (!useSms && !password.trim()) {
          setErrorMsg('请输入登录密码');
          return;
        }
        const res = await loginTeacher({
          phone: cleanPhone,
          login_type: useSms ? 'sms' : 'password',
          password: useSms ? undefined : password.trim(),
          sms_code: useSms ? smsCode.trim() : undefined,
        });
        if (res.data?.teacher) {
          setTeacherSession(res.data.teacher, res.data.quota);
          navigate(fromPath === '/auth' ? '/' : fromPath, { replace: true });
        }
      }
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.error?.message || '操作失败，请核对信息后重试');
    } finally {
      setSubmitting(false);
    }
  };

  const brandName = bootstrap?.brand_name || '理想学 · 教师备课';
  const brandTagline = bootstrap?.brand_tagline || '专为一线教师免费开放的备课课件工作台';

  return (
    <div className="min-h-screen editorial-hero-bg flex flex-col">
      {/* 顶部极简导航 */}
      <header className="w-full max-w-6xl mx-auto px-5 md:px-8 py-5 flex items-center justify-between">
        <BrandLockup />
        <div className="flex items-center gap-3 text-xs text-foreground-secondary">
          <span className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-brand-pale border border-brand-border text-brand-ink font-medium">
            <ShieldCheck size={14} />
            面向一线教师免费开放
          </span>
        </div>
      </header>

      {/* 主体左右双栏 */}
      <main className="flex-1 w-full max-w-6xl mx-auto px-5 md:px-8 py-4 md:py-10 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
        {/* 左栏：教育理念与核心价值（理想学人文排版） */}
        <section className="lg:col-span-6 space-y-7">
          <div className="space-y-4">
            <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-brand-pale border border-brand-border text-brand-ink text-xs font-medium">
              <span>{brandTagline}</span>
            </div>

            <h1 className="text-3xl sm:text-4xl xl:text-[44px] font-extrabold tracking-tight text-foreground-primary leading-[1.2]">
              少花时间调排版，
              <br />
              <span className="text-brand-600">多留心力备好课。</span>
            </h1>

            <p className="text-base text-foreground-secondary leading-relaxed max-w-xl">
              把繁琐的课件排版、配图查找与版面整理交给我们。无论新授课、专题复习课还是教研公开课，都能更从容地走上讲台，把最好的状态留给课堂上的每一个孩子。
            </p>
          </div>

          <div className="space-y-3.5">
            {VALUE_PILLARS.map((item) => (
              <div
                key={item.num}
                className="flex items-start gap-4 p-4 rounded-2xl bg-background-elevated/90 border border-border-primary shadow-warm"
              >
                <span className="flex-shrink-0 w-9 h-9 rounded-xl bg-brand-pale border border-brand-border text-brand-600 font-bold text-sm flex items-center justify-center">
                  {item.num}
                </span>
                <div>
                  <h3 className="text-sm font-bold text-foreground-primary">{item.title}</h3>
                  <p className="text-xs sm:text-sm text-foreground-secondary mt-0.5 leading-relaxed">
                    {item.desc}
                  </p>
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 pt-1 text-xs text-foreground-secondary">
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 size={14} className="text-brand-500" />
              提交教师认证即可免费使用
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 size={14} className="text-brand-500" />
              个人课件空间严格独立保存
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 size={14} className="text-brand-500" />
              无需自行配置任何模型密钥
            </span>
          </div>
        </section>

        {/* 右栏：教师认证入驻 / 登录卡片 */}
        <section className="lg:col-span-6">
          <div className="w-full max-w-[490px] mx-auto rounded-[24px] bg-background-elevated border border-border-primary shadow-warm-lg p-6 sm:p-8">
            {/* 模式切换 */}
            <div className="flex items-center justify-between mb-6">
              <div className="inline-flex p-1 rounded-full bg-background-secondary border border-border-primary">
                {bootstrap?.allow_registration !== false && (
                  <button
                    type="button"
                    onClick={() => {
                      setMode('register');
                      setErrorMsg('');
                      setInfoMsg('');
                    }}
                    className={cn(
                      'px-4 py-1.5 rounded-full text-sm font-semibold transition-all',
                      mode === 'register'
                        ? 'bg-background-elevated text-brand-600 shadow-sm'
                        : 'text-foreground-secondary hover:text-foreground-primary'
                    )}
                  >
                    教师认证入驻
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setMode('login');
                    setErrorMsg('');
                    setInfoMsg('');
                  }}
                  className={cn(
                    'px-4 py-1.5 rounded-full text-sm font-semibold transition-all',
                    mode === 'login'
                      ? 'bg-background-elevated text-brand-600 shadow-sm'
                      : 'text-foreground-secondary hover:text-foreground-primary'
                  )}
                >
                  已认证登录
                </button>
              </div>
              <span className="text-xs text-foreground-tertiary">
                {mode === 'register'
                  ? bootstrap?.teacher_auto_approve !== false
                    ? '提交后即时开通'
                    : '提交后由管理员授权'
                  : '欢迎回到备课台'}
              </span>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {/* 登录模式下支持短信与密码双栖切换 */}
              {mode === 'login' && smsEnabled && authMode === 'sms_or_password' && (
                <div className="flex gap-2 text-xs">
                  <button
                    type="button"
                    onClick={() => setLoginMethod('sms')}
                    className={cn(
                      'px-3 py-1 rounded-full border transition-colors',
                      loginMethod === 'sms'
                        ? 'bg-brand-pale border-brand-400 text-brand-ink font-medium'
                        : 'border-border-primary text-foreground-secondary'
                    )}
                  >
                    短信验证码登录
                  </button>
                  <button
                    type="button"
                    onClick={() => setLoginMethod('password')}
                    className={cn(
                      'px-3 py-1 rounded-full border transition-colors',
                      loginMethod === 'password'
                        ? 'bg-brand-pale border-brand-400 text-brand-ink font-medium'
                        : 'border-border-primary text-foreground-secondary'
                    )}
                  >
                    密码登录
                  </button>
                </div>
              )}

              {/* 手机号 */}
              <div>
                <label className="block text-sm font-medium text-foreground-primary mb-1.5">
                  手机号码 <span className="text-brand-500">*</span>
                </label>
                <div className="relative">
                  <Smartphone
                    size={16}
                    className="absolute left-3.5 top-1/2 -translate-y-1/2 text-foreground-tertiary pointer-events-none"
                  />
                  <input
                    type="tel"
                    inputMode="numeric"
                    maxLength={11}
                    placeholder="请输入 11 位手机号码"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value.replace(/\D/g, '').slice(0, 11))}
                    className="w-full h-11 pl-10 pr-4 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary placeholder:text-foreground-tertiary focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400"
                    required
                  />
                </div>
              </div>

              {/* 短信验证码（当开启短信且当前模式需要时显示） */}
              {((mode === 'register' && requireSmsOnRegister) ||
                (mode === 'login' && (authMode === 'sms_only' || (smsEnabled && loginMethod === 'sms')))) && (
                <div>
                  <label className="block text-sm font-medium text-foreground-primary mb-1.5">
                    短信验证码 <span className="text-brand-500">*</span>
                  </label>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      inputMode="numeric"
                      maxLength={6}
                      placeholder="输入 6 位验证码"
                      value={smsCode}
                      onChange={(e) => setSmsCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                      className="flex-1 h-11 px-4 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary placeholder:text-foreground-tertiary focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400"
                      required
                    />
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={handleSendSms}
                      loading={smsSending}
                      disabled={cooldown > 0}
                      className="h-11 px-4 rounded-xl whitespace-nowrap text-xs"
                    >
                      {cooldown > 0 ? `${cooldown}s 后重发` : '获取验证码'}
                    </Button>
                  </div>
                </div>
              )}

              {/* 密码框 */}
              {((mode === 'register' && showPasswordOnRegister) ||
                (mode === 'login' && !(authMode === 'sms_only' || (smsEnabled && loginMethod === 'sms')))) && (
                <div>
                  <label className="block text-sm font-medium text-foreground-primary mb-1.5">
                    {mode === 'register' ? '设置登录密码' : '登录密码'}{' '}
                    {mode === 'login' || requirePasswordOnRegister ? (
                      <span className="text-brand-500">*</span>
                    ) : (
                      <span className="text-xs font-normal text-foreground-tertiary">（选填，便于下次免短信登录）</span>
                    )}
                  </label>
                  <div className="relative">
                    <Lock
                      size={16}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 text-foreground-tertiary pointer-events-none"
                    />
                    <input
                      type="password"
                      placeholder={mode === 'register' ? '请设置至少 6 位登录密码' : '请输入登录密码'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full h-11 pl-10 pr-4 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary placeholder:text-foreground-tertiary focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400"
                      required={mode === 'login' || requirePasswordOnRegister}
                    />
                  </div>
                </div>
              )}

              {/* 教师认证专属字段 */}
              {mode === 'register' && (
                <>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-sm font-medium text-foreground-primary mb-1.5">
                        教师姓名 <span className="text-brand-500">*</span>
                      </label>
                      <div className="relative">
                        <UserIcon
                          size={15}
                          className="absolute left-3.5 top-1/2 -translate-y-1/2 text-foreground-tertiary pointer-events-none"
                        />
                        <input
                          type="text"
                          placeholder="如：林清"
                          value={name}
                          onChange={(e) => setName(e.target.value)}
                          className="w-full h-11 pl-9 pr-3.5 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary placeholder:text-foreground-tertiary focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400"
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-foreground-primary mb-1.5">
                        任教学科 <span className="text-xs font-normal text-foreground-tertiary">（选填）</span>
                      </label>
                      <input
                        type="text"
                        placeholder="如：初中物理 / 数学"
                        value={subject}
                        onChange={(e) => setSubject(e.target.value)}
                        className="w-full h-11 px-3.5 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary placeholder:text-foreground-tertiary focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-foreground-primary mb-1.5">
                      所在学校 <span className="text-brand-500">*</span>
                    </label>
                    <div className="relative">
                      <School
                        size={16}
                        className="absolute left-3.5 top-1/2 -translate-y-1/2 text-foreground-tertiary pointer-events-none"
                      />
                      <input
                        type="text"
                        placeholder="请填写学校或教研单位全称"
                        value={school}
                        onChange={(e) => setSchool(e.target.value)}
                        className="w-full h-11 pl-10 pr-4 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary placeholder:text-foreground-tertiary focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400"
                        required
                      />
                    </div>
                  </div>

                  {/* 学段点选 */}
                  <div>
                    <label className="block text-xs font-medium text-foreground-secondary mb-1.5">任教学段（选填）</label>
                    <div className="flex flex-wrap gap-1.5">
                      {STAGES.map((st) => (
                        <button
                          key={st}
                          type="button"
                          onClick={() => setStage(stage === st ? '' : st)}
                          className={cn(
                            'px-3 py-1 rounded-full text-xs border transition-colors',
                            stage === st
                              ? 'bg-brand-pale border-brand-400 text-brand-ink font-medium'
                              : 'bg-background-secondary/70 border-border-primary text-foreground-secondary hover:border-border-hover'
                          )}
                        >
                          {st}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* 头像选择与上传 */}
                  <div className="p-3.5 rounded-2xl bg-background-secondary/60 border border-border-primary flex items-center gap-3.5">
                    <TeacherAvatar avatarUrl={avatarUrl} name={name || '师'} size="md" />
                    <div className="flex-1 min-w-0 space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-foreground-primary">选择教师头像</span>
                        <input
                          ref={avatarInputRef}
                          type="file"
                          accept="image/png,image/jpeg,image/webp,image/gif"
                          onChange={handleAvatarUpload}
                          className="hidden"
                        />
                        <button
                          type="button"
                          onClick={() => avatarInputRef.current?.click()}
                          disabled={uploadingAvatar}
                          className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700"
                        >
                          <Upload size={12} />
                          <span>{uploadingAvatar ? '上传中...' : '上传照片'}</span>
                        </button>
                      </div>
                      <div className="flex items-center gap-1.5 flex-wrap">
                        {Object.entries(PRESET_AVATAR_STYLES).map(([id, st]) => (
                          <button
                            key={id}
                            type="button"
                            onClick={() => setAvatarUrl(id)}
                            style={{ backgroundColor: st.bg, color: st.fg }}
                            className={cn(
                              'w-7 h-7 rounded-full text-xs font-bold flex items-center justify-center border transition-all',
                              avatarUrl === id
                                ? 'ring-2 ring-brand-500 scale-105'
                                : 'border-black/10 opacity-80 hover:opacity-100'
                            )}
                            title={st.label}
                          >
                            {avatarUrl === id ? <Check size={12} /> : (name || '师').slice(0, 1)}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>

                  {/* 邀请码（后台开启强制或选填） */}
                  {bootstrap?.require_invite_code && (
                    <div>
                      <label className="block text-sm font-medium text-foreground-primary mb-1.5">
                        教研邀请码 <span className="text-brand-500">*</span>
                      </label>
                      <div className="relative">
                        <KeyRound
                          size={15}
                          className="absolute left-3.5 top-1/2 -translate-y-1/2 text-foreground-tertiary pointer-events-none"
                        />
                        <input
                          type="text"
                          placeholder="请输入学校或教研组邀请码"
                          value={inviteCode}
                          onChange={(e) => setInviteCode(e.target.value.toUpperCase())}
                          className="w-full h-11 pl-10 pr-4 rounded-xl border border-border-primary bg-background-primary text-sm text-foreground-primary uppercase placeholder:normal-case placeholder:text-foreground-tertiary focus:outline-none focus:ring-2 focus:ring-brand-400/35 focus:border-brand-400"
                          required
                        />
                      </div>
                    </div>
                  )}

                  {/* 协议勾选 */}
                  <label className="flex items-start gap-2.5 cursor-pointer pt-1">
                    <input
                      type="checkbox"
                      checked={agreedTerms}
                      onChange={(e) => setAgreedTerms(e.target.checked)}
                      className="mt-1 h-4 w-4 rounded border-border-hover text-brand-600 focus:ring-brand-400 accent-[#E46525]"
                    />
                    <span className="text-xs text-foreground-secondary leading-relaxed">
                      我确认本人为教育教学工作者，已阅读并同意
                      <button
                        type="button"
                        onClick={() => openLegalModal('terms')}
                        className="text-brand-600 hover:underline font-medium mx-0.5"
                      >
                        《用户服务协议》
                      </button>
                      与
                      <button
                        type="button"
                        onClick={() => openLegalModal('privacy')}
                        className="text-brand-600 hover:underline font-medium mx-0.5"
                      >
                        《个人信息与隐私保护政策》
                      </button>
                    </span>
                  </label>
                </>
              )}

              {infoMsg && (
                <div className="text-xs px-3.5 py-2.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-900/50 text-emerald-700 dark:text-emerald-300">
                  {infoMsg}
                </div>
              )}

              {errorMsg && (
                <div className="text-xs px-3.5 py-2.5 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 text-red-600 dark:text-red-300">
                  {errorMsg}
                </div>
              )}

              <Button type="submit" size="lg" className="w-full mt-2" loading={submitting}>
                <span>{mode === 'register' ? '提交教师认证并进入备课' : '登录备课工作台'}</span>
                <ArrowRight size={17} className="ml-1.5" />
              </Button>
            </form>

            <div className="mt-5 pt-4 border-t border-border-secondary flex items-center justify-between text-xs text-foreground-tertiary">
              <span>{brandName}</span>
              <Link to="/legal/privacy" className="hover:text-brand-600 inline-flex items-center gap-1">
                <FileText size={12} />
                隐私保护说明
              </Link>
            </div>
          </div>
        </section>
      </main>

      <Footer />

      {/* 协议快速阅读弹窗 */}
      <Modal
        isOpen={legalModal !== null}
        onClose={() => setLegalModal(null)}
        title={legalModal === 'privacy' ? '个人信息与隐私保护政策' : '用户服务协议'}
        size="lg"
      >
        <div className="space-y-4">
          <div className="flex items-center gap-2 pb-3 border-b border-border-secondary">
            <button
              type="button"
              onClick={() => setLegalModal('terms')}
              className={cn(
                'px-3.5 py-1.5 rounded-full text-xs font-medium transition-colors',
                legalModal === 'terms'
                  ? 'bg-brand-pale text-brand-ink border border-brand-border'
                  : 'text-foreground-secondary hover:bg-background-hover'
              )}
            >
              用户服务协议
            </button>
            <button
              type="button"
              onClick={() => setLegalModal('privacy')}
              className={cn(
                'px-3.5 py-1.5 rounded-full text-xs font-medium transition-colors',
                legalModal === 'privacy'
                  ? 'bg-brand-pale text-brand-ink border border-brand-border'
                  : 'text-foreground-secondary hover:bg-background-hover'
              )}
            >
              个人信息与隐私保护政策
            </button>
          </div>

          <div className="prose prose-sm max-w-none text-foreground-primary max-h-[55vh] overflow-y-auto pr-1">
            <Markdown>
              {legalModal === 'privacy'
                ? legalDocs?.privacy_content || '正在加载隐私保护政策...'
                : legalDocs?.terms_content || '正在加载用户服务协议...'}
            </Markdown>
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-border-secondary">
            <Button
              size="sm"
              onClick={() => {
                setAgreedTerms(true);
                setLegalModal(null);
              }}
            >
              我已阅读并同意
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
