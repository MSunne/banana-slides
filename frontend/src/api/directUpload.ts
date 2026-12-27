import apiClient from './client';
import type { ApiResponse } from '@/types';

export type DirectUploadPurpose =
  | 'reference_file'
  | 'renovation_source'
  | 'project_template'
  | 'user_template'
  | 'template_asset'
  | 'template_pdf'
  | 'material'
  | 'edit_context'
  | 'avatar'
  | 'brand_logo';

interface PresignUploadResponse {
  direct_upload: boolean;
  provider: 'qiniu' | 'local';
  upload_url?: string;
  token?: string;
  key?: string;
  storage_ref?: string;
  public_url?: string;
  content_type?: string;
  delete_after_days?: number;
  expires_at?: string | null;
}

export interface DirectUploadResult {
  storage_key: string;
  storage_ref: string;
  public_url: string;
  filename: string;
  file_size: number;
  expires_at?: string | null;
}

/**
 * Try to upload a browser File directly to Qiniu Cloud without sending bytes through the app server.
 *
 * Returns `null` when the backend indicates `direct_upload: false` (e.g. local/offline/test mode),
 * allowing callers to transparently fall back to legacy multipart uploads.
 */
export async function tryDirectUpload(
  file: File,
  options: {
    purpose: DirectUploadPurpose;
    projectId?: string | null;
  }
): Promise<DirectUploadResult | null> {
  const presignRes = await apiClient.post<ApiResponse<PresignUploadResponse>>(
    '/api/storage/presign-upload',
    {
      purpose: options.purpose,
      filename: file.name || 'file.bin',
      content_type: file.type || 'application/octet-stream',
      file_size: file.size,
      project_id: options.projectId && options.projectId !== 'none' ? options.projectId : undefined,
    }
  );

  const ticket = presignRes.data?.data;
  if (!ticket || !ticket.direct_upload || ticket.provider !== 'qiniu' || !ticket.upload_url || !ticket.token || !ticket.key) {
    return null;
  }

  const form = new FormData();
  form.append('token', ticket.token);
  form.append('key', ticket.key);
  form.append('file', file, file.name || 'file.bin');

  const uploadResp = await fetch(ticket.upload_url, {
    method: 'POST',
    body: form,
  });

  if (!uploadResp.ok) {
    let detail = '';
    try {
      detail = await uploadResp.text();
    } catch {
      // ignore
    }
    throw new Error(`云端直传失败 (HTTP ${uploadResp.status})${detail ? `: ${detail.slice(0, 180)}` : ''}`);
  }

  return {
    storage_key: ticket.key,
    storage_ref: ticket.storage_ref || `qiniu://${ticket.key}`,
    public_url: ticket.public_url || '',
    filename: file.name || 'file.bin',
    file_size: file.size,
    expires_at: ticket.expires_at,
  };
}
