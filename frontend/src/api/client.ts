import axios from 'axios';
import { isDesktop } from '@/utils';
import i18n from '@/i18n';

const DESKTOP_BACKEND_PORT_STORAGE_KEY = '__desktop_backend_port__';

function isValidPort(port: number): boolean {
  return Number.isInteger(port) && port > 0 && port <= 65535;
}

function parsePort(value: unknown): number {
  return Number.parseInt(String(value ?? ''), 10);
}

function resolveDesktopBackendPort(): number {
  const rawPort = (window as any).electronAPI?.getBackendPort?.();
  const port = parsePort(rawPort);
  if (isValidPort(port)) {
    sessionStorage.setItem(DESKTOP_BACKEND_PORT_STORAGE_KEY, String(port));
    return port;
  }

  const cachedPort = parsePort(sessionStorage.getItem(DESKTOP_BACKEND_PORT_STORAGE_KEY));
  if (isValidPort(cachedPort)) {
    return cachedPort;
  }

  console.warn('Desktop backend port is unavailable');
  return 0;
}

const isClientSideUrl = (url: string) => /^\/?(data|blob):/i.test(url);
const normalizeClientSideUrl = (url: string) => url.replace(/^\/(?=(data|blob):)/i, '');

// 桌面模式：从 URL query param 同步读取后端端口，避免异步竞态
if (isDesktop) {
  (window as any).__BACKEND_PORT__ = resolveDesktopBackendPort();
}

export function getBaseURL(): string {
  if (!isDesktop) return '';
  const port = (window as any).__BACKEND_PORT__;
  if (!isValidPort(port)) {
    console.warn('Desktop backend port is unavailable');
    return 'http://127.0.0.1:0';
  }
  return `http://127.0.0.1:${port}`;
}

// 统一下载入口：desktop 走原生保存对话框，web 走 window.open
export function triggerDownload(relativeOrAbsoluteUrl: string, filename?: string): void {
  if (!relativeOrAbsoluteUrl || typeof relativeOrAbsoluteUrl !== 'string') {
    console.warn('Invalid download URL:', relativeOrAbsoluteUrl);
    return;
  }

  if (isDesktop) {
    if (isClientSideUrl(relativeOrAbsoluteUrl)) {
      const url = normalizeClientSideUrl(relativeOrAbsoluteUrl);
      (window as any).electronAPI.downloadFile(url, filename || 'download');
      return;
    }

    const normalizedPath = relativeOrAbsoluteUrl.startsWith('/')
      ? relativeOrAbsoluteUrl
      : `/${relativeOrAbsoluteUrl}`;
    const url = /^https?:\/\//i.test(relativeOrAbsoluteUrl)
      ? relativeOrAbsoluteUrl
      : `${getBaseURL()}${normalizedPath}`;
    let fallbackFilename = 'download';
    try {
      fallbackFilename = new URL(url).pathname.split('/').pop() || 'download';
    } catch {
      fallbackFilename = relativeOrAbsoluteUrl.split('?')[0].split('/').filter(Boolean).pop() || 'download';
    }
    (window as any).electronAPI.downloadFile(url, filename || fallbackFilename);
  } else {
    // Downloads may start after a long export request, when popup activation has expired.
    const link = document.createElement('a');
    link.href = relativeOrAbsoluteUrl;
    link.rel = 'noopener';
    link.download = filename || relativeOrAbsoluteUrl.split(/[?#]/)[0].split('/').pop() || '';
    link.hidden = true;
    document.body.appendChild(link);
    try {
      link.click();
    } finally {
      link.remove();
    }
  }
}

// 创建 axios 实例（携带同域 HttpOnly Session Cookie）
export const apiClient = axios.create({
  timeout: 300000, // 5分钟超时（课件生成可能耗时较长）
  withCredentials: true,
});

// 请求拦截器
apiClient.interceptors.request.use(
  (config) => {
    const hasAbsoluteBaseURL = typeof config.baseURL === 'string' && /^https?:\/\//i.test(config.baseURL);
    const hasAbsoluteRequestURL = typeof config.url === 'string' && /^https?:\/\//i.test(config.url);
    if (!hasAbsoluteBaseURL && !hasAbsoluteRequestURL) {
      config.baseURL = getBaseURL();
    }

    // 让后端按界面语言返回用户可见的错误文案
    if (config.headers && !config.headers['Accept-Language']) {
      config.headers['Accept-Language'] = i18n.language || 'zh';
    }

    // 如果请求体是 FormData，删除 Content-Type 让浏览器自动设置
    // 浏览器会自动添加正确的 Content-Type 和 boundary
    if (config.data instanceof FormData) {
      // 不设置 Content-Type，让浏览器自动处理
      if (config.headers) {
        delete config.headers['Content-Type'];
      }
    } else if (config.headers && !config.headers['Content-Type']) {
      // 对于非 FormData 请求，默认设置为 JSON
      config.headers['Content-Type'] = 'application/json';
    }

    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

export interface QuotaExceededDetail {
  message: string;
  action_type?: string;
  contact_info?: string;
  quota?: {
    usage_date?: string;
    today_projects?: number;
    daily_project_limit?: number;
    today_images?: number;
    daily_image_limit?: number;
    total_projects?: number;
    total_project_limit?: number;
  };
}

export const QUOTA_EXCEEDED_EVENT = 'lxx:quota-exceeded';

export function emitQuotaExceeded(detail: QuotaExceededDetail): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent<QuotaExceededDetail>(QUOTA_EXCEEDED_EVENT, { detail }));
}

export function isQuotaExceededError(error: any): boolean {
  return error?.response?.status === 429 && error?.response?.data?.error?.code === 'QUOTA_EXCEEDED';
}

// 响应拦截器
apiClient.interceptors.response.use(
  (response) => {
    return response;
  },
  (error) => {
    if (error.response) {
      const errObj = error.response.data?.error;
      const code = errObj?.code;
      const status = error.response.status;
      if (
        status === 401 ||
        code === 'TEACHER_PENDING_APPROVAL' ||
        code === 'TEACHER_REJECTED' ||
        code === 'TEACHER_DISABLED'
      ) {
        window.dispatchEvent(
          new CustomEvent('lxx:auth-event', { detail: { status, code, url: error.config?.url || '' } })
        );
      }
      if (status === 429 && code === 'QUOTA_EXCEEDED') {
        emitQuotaExceeded({
          message:
            errObj?.message ||
            '您今日制作 PPT 课件已超出每日限额，如需继续使用或提升额度，请与我们联系。',
          action_type: errObj?.action_type,
          contact_info: errObj?.contact_info,
          quota: errObj?.quota,
        });
      }
      const reqUrl = String(error.config?.url || '');
      const isExpectedAuthProbe = status === 401 && (reqUrl.includes('/api/auth/me') || reqUrl.includes('/api/admin/auth/me'));
      if (!isExpectedAuthProbe) {
        console.error('API Error:', error.response.data);
      }
    } else if (error.request) {
      console.error('Network Error:', error.request);
    } else {
      console.error('Error:', error.message);
    }
    return Promise.reject(error);
  }
);

// 图片URL处理工具
// 使用相对路径，通过代理转发到后端
export const getImageUrl = (path?: string, timestamp?: string | number): string => {
  if (!path) return '';
  if (isClientSideUrl(path)) {
    return normalizeClientSideUrl(path);
  }

  // 如果已经是完整URL，直接返回（带时间戳时正确拼接 ? 或 &）
  if (path.startsWith('http://') || path.startsWith('https://')) {
    if (timestamp) {
      const ts = typeof timestamp === 'string'
        ? new Date(timestamp).getTime()
        : timestamp;
      const sep = path.includes('?') ? '&' : '?';
      return `${path}${sep}v=${ts}`;
    }
    return path;
  }
  // 使用相对路径（确保以 / 开头）
  let url = path.startsWith('/') ? path : '/' + path;

  if (isDesktop) {
    url = `${getBaseURL()}${url}`;
  }
  
  // 添加时间戳参数避免浏览器缓存（仅在提供时间戳时添加）
  if (timestamp) {
    const ts = typeof timestamp === 'string' 
      ? new Date(timestamp).getTime() 
      : timestamp;
    const sep = url.includes('?') ? '&' : '?';
    url += `${sep}v=${ts}`;
  }
  
  return url;
};

export default apiClient;
