import React, { useState, useRef, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  FolderOpen,
  ImagePlus,
  BookOpen,
  HelpCircle,
  Sun,
  Moon,
  LogOut,
  User,
  ChevronDown,
  Upload,
  Check,
  Sparkles,
} from 'lucide-react';
import { useAuthStore } from '@/store/useAuthStore';
import { useTheme } from '@/hooks/useTheme';
import { BrandLockup } from './BrandMark';
import { TeacherAvatar, PRESET_AVATAR_STYLES } from './TeacherAvatar';
import { Button } from './Button';
import { Input } from './Input';
import { Modal } from './Modal';
import { updateTeacherProfile, uploadTeacherAvatar } from '@/api/platform';
import { cn } from '@/utils';

const STAGES = ['小学', '初中', '高中', '大学/高职', '教研/培训', '其他'];

interface AppHeaderProps {
  centerSlot?: React.ReactNode;
  rightSlot?: React.ReactNode;
  onOpenMaterialGenerate?: () => void;
  onOpenMaterialCenter?: () => void;
  onOpenHelp?: () => void;
  compactBrand?: boolean;
}

export const AppHeader: React.FC<AppHeaderProps> = ({
  centerSlot,
  rightSlot,
  onOpenMaterialGenerate,
  onOpenMaterialCenter,
  onOpenHelp,
  compactBrand = false,
}) => {
  const navigate = useNavigate();
  const location = useLocation();
  const { teacher, quota, setTeacherSession, signOutTeacher } = useAuthStore();
  const { isDark, toggleTheme } = useTheme();

  const [menuOpen, setMenuOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  // Profile editor state
  const [editName, setEditName] = useState('');
  const [editSchool, setEditSchool] = useState('');
  const [editStage, setEditStage] = useState('');
  const [editSubject, setEditSubject] = useState('');
  const [editAvatar, setEditAvatar] = useState('preset:warm-book');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [profileMsg, setProfileMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const avatarInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const openProfileModal = () => {
    if (teacher) {
      setEditName(teacher.name);
      setEditSchool(teacher.school);
      setEditStage(teacher.stage || '');
      setEditSubject(teacher.subject || '');
      setEditAvatar(teacher.avatar_url || 'preset:warm-book');
    }
    setCurrentPassword('');
    setNewPassword('');
    setProfileMsg(null);
    setMenuOpen(false);
    setProfileOpen(true);
  };

  const handleAvatarFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingAvatar(true);
    setProfileMsg(null);
    try {
      const res = await uploadTeacherAvatar(file);
      if (res.data?.avatar_url) {
        setEditAvatar(res.data.avatar_url);
      }
    } catch (err: any) {
      setProfileMsg({
        type: 'err',
        text: err?.response?.data?.error?.message || '头像上传失败，请检查文件格式与大小',
      });
    } finally {
      setUploadingAvatar(false);
      e.target.value = '';
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    setProfileMsg(null);
    try {
      const res = await updateTeacherProfile({
        name: editName.trim(),
        school: editSchool.trim(),
        stage: editStage,
        subject: editSubject.trim(),
        avatar_url: editAvatar,
        ...(newPassword.trim()
          ? { current_password: currentPassword, new_password: newPassword.trim() }
          : {}),
      });
      if (res.data?.teacher) {
        setTeacherSession(res.data.teacher, res.data.quota);
      }
      setProfileMsg({ type: 'ok', text: '个人资料已保存' });
      setCurrentPassword('');
      setNewPassword('');
      setTimeout(() => setProfileOpen(false), 600);
    } catch (err: any) {
      setProfileMsg({
        type: 'err',
        text: err?.response?.data?.error?.message || '保存失败，请检查输入',
      });
    } finally {
      setSavingProfile(false);
    }
  };

  const handleLogout = async () => {
    setMenuOpen(false);
    await signOutTeacher();
    navigate('/auth', { replace: true });
  };

  const isHome = location.pathname === '/';
  const isHistory = location.pathname === '/history';

  return (
    <>
      <header className="sticky top-0 z-40 w-full h-16 bg-background-primary/88 backdrop-blur-xl border-b border-border-primary/80">
        <div className="max-w-7xl mx-auto px-4 md:px-6 h-full flex items-center justify-between gap-3">
          {/* 左侧：品牌锁标 */}
          <BrandLockup compact={compactBrand} onClick={() => navigate('/')} />

          {/* 中部：导航或编辑器步骤条 */}
          {centerSlot ? (
            <div className="flex-1 flex items-center justify-center min-w-0 px-2">{centerSlot}</div>
          ) : (
            <nav className="hidden md:flex items-center gap-1 bg-background-secondary/90 p-1 rounded-full border border-border-primary/80">
              <button
                type="button"
                onClick={() => navigate('/')}
                className={cn(
                  'px-4 py-1.5 rounded-full text-sm font-medium transition-all flex items-center gap-1.5',
                  isHome
                    ? 'bg-background-elevated text-brand-600 shadow-sm'
                    : 'text-foreground-secondary hover:text-foreground-primary'
                )}
              >
                <Sparkles size={15} />
                <span>备课台</span>
              </button>
              <button
                type="button"
                onClick={() => navigate('/history')}
                className={cn(
                  'px-4 py-1.5 rounded-full text-sm font-medium transition-all flex items-center gap-1.5',
                  isHistory
                    ? 'bg-background-elevated text-brand-600 shadow-sm'
                    : 'text-foreground-secondary hover:text-foreground-primary'
                )}
              >
                <BookOpen size={15} />
                <span>我的课件</span>
              </button>
              {onOpenMaterialCenter && (
                <button
                  type="button"
                  onClick={onOpenMaterialCenter}
                  className="px-4 py-1.5 rounded-full text-sm font-medium text-foreground-secondary hover:text-foreground-primary transition-all flex items-center gap-1.5"
                >
                  <FolderOpen size={15} />
                  <span>教学素材库</span>
                </button>
              )}
              {onOpenMaterialGenerate && (
                <button
                  type="button"
                  onClick={onOpenMaterialGenerate}
                  className="px-4 py-1.5 rounded-full text-sm font-medium text-foreground-secondary hover:text-foreground-primary transition-all flex items-center gap-1.5"
                >
                  <ImagePlus size={15} />
                  <span>配图工坊</span>
                </button>
              )}
            </nav>
          )}

          {/* 右侧：功能按钮 + 教师个人胶囊 */}
          <div className="flex items-center gap-2 flex-shrink-0">
            {rightSlot}

            {!centerSlot && (
              <button
                type="button"
                onClick={() => navigate('/history')}
                className="md:hidden px-3 py-1.5 rounded-full text-xs font-medium bg-background-secondary text-foreground-primary border border-border-primary"
              >
                我的课件
              </button>
            )}

            {onOpenHelp && (
              <button
                type="button"
                onClick={onOpenHelp}
                className="w-9 h-9 rounded-full flex items-center justify-center text-foreground-secondary hover:text-brand-600 hover:bg-brand-pale transition-colors"
                title="备课上手指南"
              >
                <HelpCircle size={18} />
              </button>
            )}

            <button
              type="button"
              onClick={toggleTheme}
              className="w-9 h-9 rounded-full flex items-center justify-center text-foreground-secondary hover:text-brand-600 hover:bg-brand-pale transition-colors"
              title={isDark ? '切换暖纸浅色' : '切换护眼深色'}
            >
              {isDark ? <Sun size={17} /> : <Moon size={17} />}
            </button>

            {teacher && (
              <div className="relative" ref={menuRef}>
                <button
                  type="button"
                  onClick={() => setMenuOpen((v) => !v)}
                  className="flex items-center gap-2 pl-1.5 pr-3 py-1 rounded-full bg-background-elevated border border-border-primary hover:border-brand-border transition-all shadow-sm"
                >
                  <TeacherAvatar avatarUrl={teacher.avatar_url} name={teacher.name} size="xs" />
                  <div className="hidden sm:block text-left leading-tight max-w-[120px]">
                    <div className="text-xs font-semibold text-foreground-primary truncate">
                      {teacher.name}老师
                    </div>
                    <div className="text-[10px] text-foreground-tertiary truncate">{teacher.school}</div>
                  </div>
                  <ChevronDown
                    size={14}
                    className={cn('text-foreground-tertiary transition-transform', menuOpen && 'rotate-180')}
                  />
                </button>

                {menuOpen && (
                  <div
                    className="absolute right-0 mt-2 w-64 rounded-2xl bg-background-elevated border border-border-primary shadow-warm-lg p-3 z-50"
                    style={{ animation: 'popIn 160ms ease-out' }}
                  >
                    <div className="flex items-center gap-3 pb-3 border-b border-border-secondary">
                      <TeacherAvatar avatarUrl={teacher.avatar_url} name={teacher.name} size="md" />
                      <div className="min-w-0 flex-1">
                        <div className="text-sm font-semibold text-foreground-primary truncate">
                          {teacher.name}老师
                        </div>
                        <div className="text-xs text-foreground-secondary truncate">{teacher.school}</div>
                        {(teacher.stage || teacher.subject) && (
                          <div className="text-[11px] text-brand-ink mt-0.5 truncate">
                            {[teacher.stage, teacher.subject].filter(Boolean).join(' · ')}
                          </div>
                        )}
                      </div>
                    </div>

                    {quota && (
                      <div className="py-2.5 border-b border-border-secondary space-y-1.5 text-xs">
                        <div className="flex justify-between text-foreground-secondary">
                          <span>今日新建课件</span>
                          <span className="font-medium text-foreground-primary">
                            {quota.today_projects} / {quota.daily_project_limit > 0 ? quota.daily_project_limit : '不限'}
                          </span>
                        </div>
                        <div className="flex justify-between text-foreground-secondary">
                          <span>今日生成版面</span>
                          <span className="font-medium text-foreground-primary">
                            {quota.today_images} / {quota.daily_image_limit > 0 ? quota.daily_image_limit : '不限'}
                          </span>
                        </div>
                      </div>
                    )}

                    <div className="pt-2 space-y-1">
                      <button
                        type="button"
                        onClick={openProfileModal}
                        className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm text-foreground-primary hover:bg-background-hover transition-colors"
                      >
                        <User size={15} className="text-foreground-secondary" />
                        <span>个人资料与密码</span>
                      </button>
                      <button
                        type="button"
                        onClick={handleLogout}
                        className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30 transition-colors"
                      >
                        <LogOut size={15} />
                        <span>退出登录</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </header>

      {/* 教师个人资料弹窗 */}
      <Modal isOpen={profileOpen} onClose={() => setProfileOpen(false)} title="教师个人资料" size="md">
        <form onSubmit={handleSaveProfile} className="space-y-4">
          <div className="flex items-center gap-4">
            <TeacherAvatar avatarUrl={editAvatar} name={editName || teacher?.name} size="lg" />
            <div className="flex-1 space-y-2">
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(PRESET_AVATAR_STYLES).map(([id, st]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setEditAvatar(id)}
                    style={{ backgroundColor: st.bg, color: st.fg }}
                    className={cn(
                      'w-7 h-7 rounded-full text-xs font-bold flex items-center justify-center border transition-all',
                      editAvatar === id ? 'ring-2 ring-brand-500 scale-105' : 'border-black/10 opacity-80 hover:opacity-100'
                    )}
                    title={st.label}
                  >
                    {editAvatar === id ? <Check size={13} /> : (editName || teacher?.name || '师').slice(0, 1)}
                  </button>
                ))}
              </div>
              <div>
                <input
                  ref={avatarInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/webp,image/gif"
                  onChange={handleAvatarFile}
                  className="hidden"
                />
                <button
                  type="button"
                  onClick={() => avatarInputRef.current?.click()}
                  disabled={uploadingAvatar}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-brand-600 hover:text-brand-700"
                >
                  <Upload size={13} />
                  <span>{uploadingAvatar ? '上传处理中...' : '上传自定义头像'}</span>
                </button>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="教师姓名"
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
              required
            />
            <Input
              label="任教学科（选填）"
              placeholder="如：初中物理、高中数学"
              value={editSubject}
              onChange={(e) => setEditSubject(e.target.value)}
            />
          </div>

          <Input
            label="所在学校"
            value={editSchool}
            onChange={(e) => setEditSchool(e.target.value)}
            required
          />

          <div>
            <label className="block text-sm font-medium text-foreground-primary mb-1.5">任教学段（选填）</label>
            <div className="flex flex-wrap gap-2">
              {STAGES.map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setEditStage(editStage === st ? '' : st)}
                  className={cn(
                    'px-3 py-1 rounded-full text-xs font-medium border transition-colors',
                    editStage === st
                      ? 'bg-brand-pale border-brand-400 text-brand-ink'
                      : 'bg-background-secondary border-border-primary text-foreground-secondary hover:border-border-hover'
                  )}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>

          <div className="pt-3 border-t border-border-secondary space-y-3">
            <div className="text-xs font-medium text-foreground-secondary">修改登录密码（不修改请留空）</div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {teacher?.has_password && (
                <Input
                  type="password"
                  placeholder="输入当前密码"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                />
              )}
              <Input
                type="password"
                placeholder="设置新密码（至少 6 位）"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </div>
          </div>

          {profileMsg && (
            <div
              className={cn(
                'text-xs px-3.5 py-2.5 rounded-xl',
                profileMsg.type === 'ok'
                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                  : 'bg-red-50 text-red-600 border border-red-200'
              )}
            >
              {profileMsg.text}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => setProfileOpen(false)}>
              取消
            </Button>
            <Button type="submit" loading={savingProfile}>
              保存修改
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
};
