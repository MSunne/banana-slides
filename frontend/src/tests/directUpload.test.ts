import { beforeEach, describe, expect, it, vi } from 'vitest';
import apiClient from '@/api/client';
import { tryDirectUpload } from '@/api/directUpload';
import { uploadMaterial, uploadReferenceFile } from '@/api/endpoints';

describe('directUpload & endpoints integration', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('returns null when backend reports local mode (direct_upload: false)', async () => {
    vi.spyOn(apiClient, 'post').mockResolvedValueOnce({
      data: {
        success: true,
        data: { direct_upload: false, provider: 'local' },
      },
    } as any);

    const file = new File(['hello'], 'lesson.pdf', { type: 'application/pdf' });
    const res = await tryDirectUpload(file, { purpose: 'reference_file', projectId: 'proj-1' });
    expect(res).toBeNull();
  });

  it('uploads directly to Qiniu upload_url without sending file bytes to backend', async () => {
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValueOnce({
      data: {
        success: true,
        data: {
          direct_upload: true,
          provider: 'qiniu',
          upload_url: 'https://upload-z2.qiniup.com',
          token: 'test_ak:sign:policy',
          key: 'lxx-ppt/projects/proj-1/reference-files/abc_lesson.pdf',
          storage_ref: 'qiniu://lxx-ppt/projects/proj-1/reference-files/abc_lesson.pdf',
          public_url: 'https://edoss.sunne.xyz/lxx-ppt/projects/proj-1/reference-files/abc_lesson.pdf',
          delete_after_days: 14,
          expires_at: '2027-01-10T00:00:00Z',
        },
      },
    } as any);

    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ key: 'lxx-ppt/projects/proj-1/reference-files/abc_lesson.pdf' }), {
        status: 200,
      })
    );

    const file = new File(['pdf-bytes'], 'lesson.pdf', { type: 'application/pdf' });
    const result = await tryDirectUpload(file, { purpose: 'reference_file', projectId: 'proj-1' });

    expect(postSpy).toHaveBeenCalledWith('/api/storage/presign-upload', {
      purpose: 'reference_file',
      filename: 'lesson.pdf',
      content_type: 'application/pdf',
      file_size: file.size,
      project_id: 'proj-1',
    });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [url, init] = fetchSpy.mock.calls[0];
    expect(url).toBe('https://upload-z2.qiniup.com');
    expect(init?.method).toBe('POST');
    expect(init?.body).toBeInstanceOf(FormData);
    const sentForm = init?.body as FormData;
    expect(sentForm.get('token')).toBe('test_ak:sign:policy');
    expect(sentForm.get('key')).toBe('lxx-ppt/projects/proj-1/reference-files/abc_lesson.pdf');

    expect(result).toEqual({
      storage_key: 'lxx-ppt/projects/proj-1/reference-files/abc_lesson.pdf',
      storage_ref: 'qiniu://lxx-ppt/projects/proj-1/reference-files/abc_lesson.pdf',
      public_url: 'https://edoss.sunne.xyz/lxx-ppt/projects/proj-1/reference-files/abc_lesson.pdf',
      filename: 'lesson.pdf',
      file_size: file.size,
      expires_at: '2027-01-10T00:00:00Z',
    });
  });

  it('registers reference file via JSON after direct upload and falls back to multipart in local mode', async () => {
    const file = new File(['abc'], 'notes.pdf', { type: 'application/pdf' });

    // 1. Direct upload path
    const postSpy = vi
      .spyOn(apiClient, 'post')
      .mockResolvedValueOnce({
        data: {
          success: true,
          data: {
            direct_upload: true,
            provider: 'qiniu',
            upload_url: 'https://upload-z2.qiniup.com',
            token: 'tok',
            key: 'lxx-ppt/reference-files/notes.pdf',
            storage_ref: 'qiniu://lxx-ppt/reference-files/notes.pdf',
            public_url: 'https://edoss.sunne.xyz/lxx-ppt/reference-files/notes.pdf',
          },
        },
      } as any)
      .mockResolvedValueOnce({
        data: { success: true, data: { file: { id: 'rf-1', filename: 'notes.pdf' } } },
      } as any);
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response('{}', { status: 200 }));

    const directResp = await uploadReferenceFile(file, null);
    expect(directResp.data?.file.id).toBe('rf-1');
    expect(postSpy).toHaveBeenNthCalledWith(2, '/api/reference-files/upload', {
      storage_key: 'lxx-ppt/reference-files/notes.pdf',
      filename: 'notes.pdf',
      file_size: file.size,
      project_id: null,
    });

    // 2. Local fallback path for uploadMaterial
    postSpy
      .mockResolvedValueOnce({
        data: { success: true, data: { direct_upload: false, provider: 'local' } },
      } as any)
      .mockResolvedValueOnce({
        data: { success: true, data: { id: 'mat-1', url: '/files/materials/a.png' } },
      } as any);

    const img = new File(['png'], 'a.png', { type: 'image/png' });
    const matResp = await uploadMaterial(img, 'proj-1', true);
    expect(matResp.data?.id).toBe('mat-1');
    const [fallbackUrl, fallbackBody] = postSpy.mock.calls[3];
    expect(fallbackUrl).toBe('/api/projects/proj-1/materials/upload?generate_caption=true');
    expect(fallbackBody).toBeInstanceOf(FormData);
  });

  it('throws clear error when Qiniu edge upload fails', async () => {
    vi.spyOn(apiClient, 'post').mockResolvedValueOnce({
      data: {
        success: true,
        data: {
          direct_upload: true,
          provider: 'qiniu',
          upload_url: 'https://upload-z2.qiniup.com',
          token: 'bad',
          key: 'lxx-ppt/materials/a.png',
        },
      },
    } as any);
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response('{"error":"bad token"}', { status: 401 })
    );

    const img = new File(['png'], 'a.png', { type: 'image/png' });
    await expect(tryDirectUpload(img, { purpose: 'material' })).rejects.toThrow(/云端直传失败 \(HTTP 401\)/);
  });
});
