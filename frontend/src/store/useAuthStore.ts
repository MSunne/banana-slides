import { create } from 'zustand';
import {
  getAdminMe,
  getPublicBootstrap,
  getTeacherMe,
  logoutTeacher,
  adminLogout,
  type AdminUserInfo,
  type BootstrapConfig,
  type TeacherProfile,
  type TeacherQuota,
} from '@/api/platform';

interface AuthState {
  bootstrap: BootstrapConfig | null;
  bootstrapLoaded: boolean;
  bootstrapError: string | null;

  teacher: TeacherProfile | null;
  quota: TeacherQuota | null;
  teacherChecked: boolean;

  admin: AdminUserInfo | null;
  adminChecked: boolean;

  loadBootstrap: () => Promise<BootstrapConfig | null>;
  refreshTeacher: () => Promise<TeacherProfile | null>;
  setTeacherSession: (teacher: TeacherProfile | null, quota?: TeacherQuota | null) => void;
  signOutTeacher: () => Promise<void>;

  refreshAdmin: () => Promise<AdminUserInfo | null>;
  setAdminSession: (admin: AdminUserInfo | null) => void;
  signOutAdmin: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => ({
  bootstrap: null,
  bootstrapLoaded: false,
  bootstrapError: null,

  teacher: null,
  quota: null,
  teacherChecked: false,

  admin: null,
  adminChecked: false,

  loadBootstrap: async () => {
    try {
      const res = await getPublicBootstrap();
      const cfg = res.data || null;
      if (cfg?.brand_name) {
        document.title = `${cfg.brand_name} — ${cfg.brand_subtitle}`;
      }
      set({ bootstrap: cfg, bootstrapLoaded: true, bootstrapError: null });
      return cfg;
    } catch {
      set({ bootstrapLoaded: true, bootstrapError: '无法连接到后端服务，请稍后重试' });
      return null;
    }
  },

  refreshTeacher: async () => {
    try {
      const res = await getTeacherMe();
      const teacher = res.data?.teacher || null;
      const quota = res.data?.quota || null;
      set({ teacher, quota, teacherChecked: true });
      return teacher;
    } catch {
      set({ teacher: null, quota: null, teacherChecked: true });
      return null;
    }
  },

  setTeacherSession: (teacher, quota = null) => {
    set({ teacher, quota: quota ?? null, teacherChecked: true });
  },

  signOutTeacher: async () => {
    try {
      await logoutTeacher();
    } catch {
      // ignore
    }
    localStorage.removeItem('currentProjectId');
    sessionStorage.removeItem('lxx-runtime-config');
    set({ teacher: null, quota: null, teacherChecked: true });
  },

  refreshAdmin: async () => {
    try {
      const res = await getAdminMe();
      const admin = res.data?.admin || null;
      set({ admin, adminChecked: true });
      return admin;
    } catch {
      set({ admin: null, adminChecked: true });
      return null;
    }
  },

  setAdminSession: (admin) => {
    set({ admin, adminChecked: true });
  },

  signOutAdmin: async () => {
    try {
      await adminLogout();
    } catch {
      // ignore
    }
    set({ admin: null, adminChecked: true });
  },
}));
