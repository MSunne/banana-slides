import apiClient from './client';
import { tryDirectUpload } from './directUpload';
import type { ApiResponse } from '@/types';

export interface PresetAvatar {
  id: string;
  label: string;
  bg: string;
  fg: string;
}

export interface BootstrapConfig {
  brand_name: string;
  brand_subtitle: string;
  brand_tagline: string;
  brand_logo_url: string | null;
  footer_copyright: string;
  icp_number: string;
  contact_info: string;
  allow_registration: boolean;
  sms_enabled: boolean;
  auth_mode: 'password_only' | 'sms_only' | 'sms_or_password';
  teacher_auto_approve: boolean;
  require_invite_code: boolean;
  terms_version: string;
  file_retention_days?: number;
  direct_upload_enabled?: boolean;
  preset_avatars: PresetAvatar[];
}

export interface TeacherProfile {
  id: string;
  phone: string;
  name: string;
  school: string;
  stage: string;
  subject: string;
  avatar_url: string;
  status: 'pending' | 'approved' | 'rejected' | 'disabled';
  reject_reason: string;
  has_password: boolean;
  preferences: TeacherRuntimeConfig;
  agreed_terms_version: string;
  agreed_terms_at: string | null;
  last_login_at: string | null;
  created_at: string | null;
  updated_at: string | null;
  // Admin-only fields
  admin_note?: string;
  authorized_by?: string;
  authorized_at?: string | null;
  daily_project_limit?: number | null;
  daily_image_limit?: number | null;
  invite_code_used?: string;
  project_count?: number;
  today_projects?: number;
  today_images?: number;
  effective_daily_project_limit?: number;
  effective_daily_image_limit?: number;
}

export interface TeacherQuota {
  usage_date: string;
  today_projects: number;
  daily_project_limit: number;
  today_images: number;
  daily_image_limit: number;
  total_projects: number;
  total_project_limit: number;
}

export interface TeacherRuntimeConfig {
  output_language?: string;
  image_resolution?: string;
  image_aspect_ratio?: string;
  elevenlabs_enabled?: boolean;
  description_generation_mode?: 'streaming' | 'parallel';
  description_extra_fields?: string[];
  image_prompt_extra_fields?: string[];
  enable_image_quality_control?: boolean;
}

export interface LegalDocuments {
  version: string;
  brand_name: string;
  terms_content: string;
  privacy_content: string;
  updated_at: string | null;
}

export interface AdminUserInfo {
  id: string;
  username: string;
  display_name: string;
  role: 'super_admin' | 'operator';
  is_active: boolean;
  last_login_at: string | null;
  created_at: string | null;
}

export interface PlatformAdminSettings {
  brand_name: string;
  brand_subtitle: string;
  brand_tagline: string;
  brand_logo_url: string | null;
  footer_copyright: string;
  icp_number: string;
  contact_info: string;
  allow_registration: boolean;
  auth_mode: 'password_only' | 'sms_only' | 'sms_or_password';
  effective_auth_mode: 'password_only' | 'sms_only' | 'sms_or_password';
  teacher_auto_approve: boolean;
  require_invite_code: boolean;
  default_daily_project_limit: number;
  default_daily_image_limit: number;
  default_total_project_limit: number;
  export_extractor_method: 'hybrid' | 'mineru';
  export_inpaint_method: 'hybrid' | 'generative' | 'baidu';
  enable_icon_subject_extraction: boolean;
  export_allow_partial: boolean;
  storage_provider: 'qiniu' | 'local';
  qiniu_endpoint: string;
  qiniu_upload_url: string;
  qiniu_effective_upload_url: string;
  qiniu_public_domain: string;
  qiniu_use_https: boolean;
  qiniu_access_key: string;
  qiniu_secret_key_configured: boolean;
  qiniu_secret_key_length: number;
  qiniu_bucket: string;
  qiniu_prefix: string;
  qiniu_bucket_access: 'public' | 'private';
  file_retention_days: number;
  sms_enabled: boolean;
  sms_provider: 'aliyun_dysmsapi' | 'aliyun_dypnsapi';
  sms_access_key_id: string;
  sms_access_key_secret_configured: boolean;
  sms_access_key_secret_length: number;
  sms_sign_name: string;
  sms_template_code: string;
  sms_template_param: string;
  sms_endpoint: string;
  sms_region_id: string;
  sms_scheme_name: string;
  sms_country_code: string;
  sms_out_id: string;
  sms_up_extend_code: string;
  sms_extra_params_json: string;
  sms_code_ttl_seconds: number;
  sms_cooldown_seconds: number;
  sms_daily_limit_per_phone: number;
  sms_defaults: Record<string, string>;
  sms_all_defaults: Record<string, Record<string, string>>;
  terms_version: string;
  terms_content: string;
  privacy_content: string;
  updated_at: string | null;
}

export interface InviteCodeItem {
  id: string;
  code: string;
  label: string;
  school_hint: string;
  max_uses: number;
  used_count: number;
  auto_approve: boolean;
  expires_at: string | null;
  is_active: boolean;
  created_by: string;
  created_at: string | null;
}

export interface AdminAuditLogItem {
  id: number;
  admin_id: string | null;
  admin_username: string;
  action: string;
  target_type: string;
  target_id: string;
  detail: Record<string, unknown>;
  ip_address: string;
  created_at: string | null;
}

export interface AdminDashboardData {
  teachers: {
    total: number;
    approved: number;
    pending: number;
    rejected: number;
    disabled: number;
  };
  projects: {
    total: number;
    today_created: number;
    today_images: number;
  };
  trend_7d: Array<{ date: string; projects: number; images: number }>;
  policy: {
    sms_enabled: boolean;
    teacher_auto_approve: boolean;
    require_invite_code: boolean;
    allow_registration: boolean;
  };
}

// ---------------------------------------------------------------------------
// Public & Teacher Auth APIs
// ---------------------------------------------------------------------------
export const getPublicBootstrap = async (): Promise<ApiResponse<BootstrapConfig>> => {
  const res = await apiClient.get<ApiResponse<BootstrapConfig>>('/api/public/bootstrap');
  return res.data;
};

export const getPublicLegal = async (): Promise<ApiResponse<LegalDocuments>> => {
  const res = await apiClient.get<ApiResponse<LegalDocuments>>('/api/public/legal');
  return res.data;
};

export const sendAuthSms = async (phone: string, purpose: string = 'auth') => {
  const res = await apiClient.post<ApiResponse<{ cooldown_seconds: number; ttl_seconds: number; request_id: string }>>(
    '/api/auth/sms/send',
    { phone, purpose }
  );
  return res.data;
};

export const uploadTeacherAvatar = async (file: File) => {
  const direct = await tryDirectUpload(file, { purpose: 'avatar' });
  if (direct) {
    const res = await apiClient.post<ApiResponse<{ avatar_url: string }>>('/api/auth/avatar-upload', {
      storage_key: direct.storage_key,
    });
    return res.data;
  }
  const form = new FormData();
  form.append('avatar', file);
  const res = await apiClient.post<ApiResponse<{ avatar_url: string }>>('/api/auth/avatar-upload', form);
  return res.data;
};

export const registerTeacher = async (payload: {
  phone: string;
  name: string;
  school: string;
  stage?: string;
  subject?: string;
  avatar_url?: string;
  password?: string;
  sms_code?: string;
  invite_code?: string;
  agreed_terms: boolean;
}) => {
  const res = await apiClient.post<ApiResponse<{ teacher: TeacherProfile; quota: TeacherQuota }>>(
    '/api/auth/register',
    payload
  );
  return res.data;
};

export const loginTeacher = async (payload: {
  phone: string;
  login_type?: 'password' | 'sms';
  password?: string;
  sms_code?: string;
}) => {
  const res = await apiClient.post<ApiResponse<{ teacher: TeacherProfile; quota: TeacherQuota }>>(
    '/api/auth/login',
    payload
  );
  return res.data;
};

export const logoutTeacher = async () => {
  const res = await apiClient.post<ApiResponse<null>>('/api/auth/logout');
  return res.data;
};

export const getTeacherMe = async () => {
  const res = await apiClient.get<ApiResponse<{ teacher: TeacherProfile; quota: TeacherQuota }>>('/api/auth/me');
  return res.data;
};

export const updateTeacherProfile = async (payload: {
  name?: string;
  school?: string;
  stage?: string;
  subject?: string;
  avatar_url?: string;
  current_password?: string;
  new_password?: string;
  resubmit?: boolean;
}) => {
  const res = await apiClient.put<ApiResponse<{ teacher: TeacherProfile; quota: TeacherQuota }>>(
    '/api/auth/profile',
    payload
  );
  return res.data;
};

export const getTeacherRuntimeConfig = async () => {
  const res = await apiClient.get<ApiResponse<TeacherRuntimeConfig>>('/api/auth/runtime-config');
  return res.data;
};

export const updateTeacherPreferences = async (payload: Partial<TeacherRuntimeConfig>) => {
  const res = await apiClient.put<ApiResponse<TeacherRuntimeConfig>>('/api/auth/preferences', payload);
  return res.data;
};

export const getTeacherElevenLabsVoices = async () => {
  const res = await apiClient.get<
    ApiResponse<{
      voices: { id: string; name: string; category: string; languages?: string[]; accent?: string | null }[];
    }>
  >('/api/auth/elevenlabs-voices');
  return res.data;
};

// ---------------------------------------------------------------------------
// Admin APIs
// ---------------------------------------------------------------------------
export const adminLogin = async (username: string, password: string) => {
  const res = await apiClient.post<ApiResponse<{ admin: AdminUserInfo }>>('/api/admin/auth/login', {
    username,
    password,
  });
  return res.data;
};

export const adminLogout = async () => {
  const res = await apiClient.post<ApiResponse<null>>('/api/admin/auth/logout');
  return res.data;
};

export const getAdminMe = async () => {
  const res = await apiClient.get<ApiResponse<{ admin: AdminUserInfo }>>('/api/admin/auth/me');
  return res.data;
};

export const changeAdminPassword = async (current_password: string, new_password: string) => {
  const res = await apiClient.put<ApiResponse<null>>('/api/admin/auth/password', {
    current_password,
    new_password,
  });
  return res.data;
};

export const getAdminDashboard = async () => {
  const res = await apiClient.get<ApiResponse<AdminDashboardData>>('/api/admin/dashboard');
  return res.data;
};

export const listAdminTeachers = async (params?: {
  status?: string;
  q?: string;
  page?: number;
  page_size?: number;
}) => {
  const res = await apiClient.get<
    ApiResponse<{ teachers: TeacherProfile[]; total: number; page: number; page_size: number }>
  >('/api/admin/teachers', { params });
  return res.data;
};

export const getAdminTeacherDetail = async (teacherId: string) => {
  const res = await apiClient.get<
    ApiResponse<
      TeacherProfile & {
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
      }
    >
  >(`/api/admin/teachers/${teacherId}`);
  return res.data;
};

export const updateAdminTeacher = async (
  teacherId: string,
  payload: {
    name?: string;
    school?: string;
    stage?: string;
    subject?: string;
    admin_note?: string;
    daily_project_limit?: number | null;
    daily_image_limit?: number | null;
  }
) => {
  const res = await apiClient.put<ApiResponse<TeacherProfile>>(`/api/admin/teachers/${teacherId}`, payload);
  return res.data;
};

export const authorizeAdminTeacher = async (
  teacherId: string,
  action: 'approve' | 'reject' | 'disable' | 'enable' | 'pending',
  reason?: string
) => {
  const res = await apiClient.post<ApiResponse<TeacherProfile>>(
    `/api/admin/teachers/${teacherId}/authorize`,
    { action, reason }
  );
  return res.data;
};

export const batchAuthorizeAdminTeachers = async (
  teacher_ids: string[],
  action: 'approve' | 'reject' | 'disable' | 'enable',
  reason?: string
) => {
  const res = await apiClient.post<ApiResponse<{ updated: number }>>('/api/admin/teachers/batch-authorize', {
    teacher_ids,
    action,
    reason,
  });
  return res.data;
};

export const resetAdminTeacherPassword = async (teacherId: string, new_password: string) => {
  const res = await apiClient.post<ApiResponse<null>>(`/api/admin/teachers/${teacherId}/reset-password`, {
    new_password,
  });
  return res.data;
};

export const getAdminPlatformSettings = async () => {
  const res = await apiClient.get<ApiResponse<PlatformAdminSettings>>('/api/admin/platform-settings');
  return res.data;
};

export const updateAdminPlatformSettings = async (payload: Record<string, unknown>) => {
  const res = await apiClient.put<ApiResponse<PlatformAdminSettings>>('/api/admin/platform-settings', payload);
  return res.data;
};

export const uploadAdminBrandLogo = async (file: File) => {
  const direct = await tryDirectUpload(file, { purpose: 'brand_logo' });
  if (direct) {
    const res = await apiClient.post<ApiResponse<{ brand_logo_url: string }>>(
      '/api/admin/platform-settings/logo',
      { storage_key: direct.storage_key }
    );
    return res.data;
  }
  const form = new FormData();
  form.append('logo', file);
  const res = await apiClient.post<ApiResponse<{ brand_logo_url: string }>>(
    '/api/admin/platform-settings/logo',
    form
  );
  return res.data;
};

export const testAdminStorage = async (config?: Record<string, unknown>) => {
  const res = await apiClient.post<ApiResponse<Record<string, unknown>>>('/api/admin/storage/test', {
    config,
  });
  return res.data;
};

export const triggerAdminRetentionCleanup = async () => {
  const res = await apiClient.post<ApiResponse<Record<string, unknown>>>('/api/admin/storage/cleanup');
  return res.data;
};

export const sendAdminTestSms = async (phone: string, config?: Record<string, unknown>) => {
  const res = await apiClient.post<ApiResponse<Record<string, unknown>>>('/api/admin/sms/test', {
    phone,
    config,
  });
  return res.data;
};

export const listAdminInviteCodes = async () => {
  const res = await apiClient.get<ApiResponse<{ invite_codes: InviteCodeItem[] }>>('/api/admin/invite-codes');
  return res.data;
};

export const createAdminInviteCode = async (payload: {
  code?: string;
  label?: string;
  school_hint?: string;
  max_uses?: number;
  auto_approve?: boolean;
}) => {
  const res = await apiClient.post<ApiResponse<{ invite_code: InviteCodeItem }>>(
    '/api/admin/invite-codes',
    payload
  );
  return res.data;
};

export const updateAdminInviteCode = async (
  inviteId: string,
  payload: { is_active?: boolean; auto_approve?: boolean; label?: string; max_uses?: number }
) => {
  const res = await apiClient.put<ApiResponse<{ invite_code: InviteCodeItem }>>(
    `/api/admin/invite-codes/${inviteId}`,
    payload
  );
  return res.data;
};

export const deleteAdminInviteCode = async (inviteId: string) => {
  const res = await apiClient.delete<ApiResponse<null>>(`/api/admin/invite-codes/${inviteId}`);
  return res.data;
};

export const listAdminAuditLogs = async (page = 1, page_size = 30) => {
  const res = await apiClient.get<
    ApiResponse<{ logs: AdminAuditLogItem[]; total: number; page: number; page_size: number }>
  >('/api/admin/audit-logs', { params: { page, page_size } });
  return res.data;
};

export const listAdminAccounts = async () => {
  const res = await apiClient.get<ApiResponse<{ admins: AdminUserInfo[] }>>('/api/admin/admins');
  return res.data;
};

export const createAdminAccount = async (payload: {
  username: string;
  password: string;
  display_name?: string;
  role?: 'super_admin' | 'operator';
}) => {
  const res = await apiClient.post<ApiResponse<{ admin: AdminUserInfo }>>('/api/admin/admins', payload);
  return res.data;
};

export const updateAdminAccount = async (
  adminId: string,
  payload: { is_active?: boolean; display_name?: string; password?: string }
) => {
  const res = await apiClient.put<ApiResponse<{ admin: AdminUserInfo }>>(`/api/admin/admins/${adminId}`, payload);
  return res.data;
};
