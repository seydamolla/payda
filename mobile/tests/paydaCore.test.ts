import { connectionHint, mobileServer } from '../src/core/config/env';
import test from 'node:test';
import assert from 'node:assert/strict';
import { PaydaApiClient } from '../src/core/api/client';
import { createPaydaApi } from '../src/core/api/endpoints';
import { PaydaApiError } from '../src/core/api/errors';
import { safeLogger } from '../src/core/logging/safeLogger';
import {
  assertApproveAllowed,
  isLocalOnlyProjectId,
  KeyValueStorage,
  OfflineDraftStore,
  reconcileDraftWithServer,
} from '../src/core/storage/offlineDraftCore';
import {
  estimatePdfPageCountFromBytes,
  MAX_SOURCE_FILE_BYTES,
  validateSingleSourceFile,
  validateSourceSelection,
} from '../src/core/validation/fileLimits';
import {
  findForbiddenTerms,
  formatCheckSummaryText,
} from '../src/core/validation/terminologyGuard';
import type { Project } from '../src/domain/models';

function mobileCapabilities() {
  return new Response(JSON.stringify({service: 'payda-mobile', capabilities: ['projects', 'sync-draft']}));
}

function createMemoryStorage(): KeyValueStorage {
  const store = new Map<string, string>();
  return {
    async getAllKeys() { return Array.from(store.keys()); },
    async getItem(key: string) {
      return store.get(key) ?? null;
    },
    async setItem(key: string, value: string) {
      store.set(key, value);
    },
    async removeItem(key: string) {
      store.delete(key);
    },
  };
}

function makeProject(rev = 1): Project {
  const now = '2026-12-19T12:00:00Z';
  return {
    id: 'proj-1',
    rev,
    status: 'IN_REVIEW',
    subject: 'Matematik',
    grade_level: 5,
    output_language: 'tr',
    estimated_minutes: 25,
    question_count: 4,
    learning_goal: 'Kesirleri karşılaştırır.',
    support_preferences: {
      standard: {
        short_sentences: false,
        wide_spacing: false,
        step_by_step: false,
        hints: false,
        glossary: false,
        second_language: false,
      },
      supported: {
        short_sentences: true,
        wide_spacing: true,
        step_by_step: true,
        hints: true,
        glossary: false,
        second_language: false,
      },
    },
    sources: [],
    created_at: now,
    updated_at: now,
  };
}

test('API client enforces base_rev on all PUT/PATCH/POST requests', async () => {
  const client = new PaydaApiClient({
    baseUrl: 'http://localhost:8000/api/v1',
    fetchImpl: async () => new Response('{}', { status: 200 }),
  });

  await assert.rejects(
    () =>
      client.request({
        method: 'PATCH',
        path: '/projects/proj-1/revisions',
        body: { prompt: 'Yeni soru' },
      }),
    (err: unknown) =>
      err instanceof PaydaApiError && err.code === 'MISSING_BASE_REV'
  );
});

test('API client maps 409, 413, 422, 503 into Turkish PaydaApiError', async () => {
  const cases: {
    status: number;
    body: string;
    expectedCode: PaydaApiError['code'];
    expectedFragment: string;
  }[] = [
    {
      status: 409,
      body: JSON.stringify({ current_rev: 7 }),
      expectedCode: 'REVISION_CONFLICT',
      expectedFragment: 'rev 7',
    },
    {
      status: 413,
      body: JSON.stringify({ detail: 'Too large' }),
      expectedCode: 'PAYLOAD_TOO_LARGE',
      expectedFragment: '10 MB',
    },
    {
      status: 422,
      body: JSON.stringify({
        detail: [{ loc: ['body', 'learning_goal'], msg: 'alan boş olamaz' }],
      }),
      expectedCode: 'VALIDATION_OR_CONTENT_BLOCK',
      expectedFragment: 'learning_goal: alan boş olamaz',
    },
    {
      status: 503,
      body: JSON.stringify({ detail: 'Model unavailable' }),
      expectedCode: 'SERVICE_UNAVAILABLE',
      expectedFragment: '503',
    },
  ];

  for (const tc of cases) {
    const client = new PaydaApiClient({
      baseUrl: 'http://localhost:8000/api/v1',
      fetchImpl: async (input) => String(input).endsWith('/capabilities')
        ? mobileCapabilities() : new Response(tc.body, { status: tc.status }),
    });

    await assert.rejects(
      () =>
        client.request({
          method: 'POST',
          path: '/projects/proj-1/checks',
          baseRev: 3,
          body: {},
        }),
      (err: unknown) => {
        if (!(err instanceof PaydaApiError)) return false;
        assert.equal(err.code, tc.expectedCode);
        assert.equal(err.status, tc.status);
        assert.ok(err.userMessage.includes(tc.expectedFragment));
        return true;
      }
    );
  }
});

test('Endpoints send base_rev and call expected /api/v1 paths', async () => {
  const recorded: { url: string; method: string; body?: string }[] = [];
  const client = new PaydaApiClient({
    baseUrl: 'http://localhost:8000/api/v1',
    fetchImpl: async (input, init) => {
      if (String(input).endsWith('/capabilities')) return mobileCapabilities();
      recorded.push({
        url: String(input),
        method: init?.method ?? 'GET',
        body: typeof init?.body === 'string' ? init.body : undefined,
      });
      return new Response(JSON.stringify({ job_id: 'job-9', status: 'QUEUED' }), {
        status: 202,
      });
    },
  });
  const api = createPaydaApi(client);

  const genRes = await api.generateProject('proj-1', {
    base_rev: 4,
    learning_goal: 'Kesir toplama',
    support_preferences: makeProject().support_preferences,
  });

  assert.equal(genRes.job_id, 'job-9');
  assert.equal(recorded[0].url, 'http://localhost:8000/api/v1/projects/proj-1/generate');
  assert.equal(recorded[0].method, 'POST');
  assert.equal(JSON.parse(recorded[0].body ?? '{}').base_rev, 4);

  await api.createExport('proj-1', {
    base_rev: 5,
    kind: 'teacher_key',
    preview_confirmed: true,
  });
  assert.equal(recorded[1].url, 'http://localhost:8000/api/v1/projects/proj-1/exports');
  assert.equal(JSON.parse(recorded[1].body ?? '{}').kind, 'teacher_key');
  assert.equal(JSON.parse(recorded[1].body ?? '{}').base_rev, 5);
});

test('File limit validation enforces 10 MB, 5 pages, and allowed MIME types', () => {
  assert.equal(
    validateSingleSourceFile({
      uri: 'file:///doc.pdf',
      name: 'doc.pdf',
      mimeType: 'application/pdf',
      sizeBytes: MAX_SOURCE_FILE_BYTES + 1,
      pageCount: 2,
    }).valid,
    false
  );

  assert.equal(
    validateSingleSourceFile({
      uri: 'file:///doc.pdf',
      name: 'doc.pdf',
      mimeType: 'application/pdf',
      sizeBytes: 1024,
      pageCount: 6,
    }).valid,
    false
  );

  assert.equal(
    validateSingleSourceFile({
      uri: 'file:///notes.docx',
      name: 'notes.docx',
      mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      sizeBytes: 1024,
    }).valid,
    false
  );

  assert.equal(
    validateSourceSelection([
      { uri: 'file:///1.webp', name: '1.webp', mimeType: 'image/webp', sizeBytes: 1000, pageCount: 3 },
      { uri: 'file:///2.png', name: '2.png', mimeType: 'image/png', sizeBytes: 1000, pageCount: 3 },
    ]).valid,
    false
  );

  assert.equal(
    validateSourceSelection([
      { uri: 'file:///1.jpg', name: '1.jpg', mimeType: 'image/jpeg', sizeBytes: 500_000, pageCount: 2 },
      { uri: 'file:///2.webp', name: '2.webp', mimeType: 'image/webp', sizeBytes: 500_000, pageCount: 3 },
    ]).valid,
    true
  );

  const fakePdf = '%PDF-1.4\n/Type /Pages\n/Type /Page\n/Type /Page\n/Type /Page';
  assert.equal(estimatePdfPageCountFromBytes(fakePdf), 3);
});

test('Offline draft never holds approve authority and detects rev conflicts', async () => {
  const store = new OfflineDraftStore(createMemoryStorage());
  const draft = await store.saveDraft(makeProject(2), 2, 'Çevrimdışı düzenleme');

  assert.equal(draft.can_approve, false);
  assert.equal(
    reconcileDraftWithServer(draft, makeProject(2)).status,
    'MATCHED'
  );
  assert.equal(
    reconcileDraftWithServer(draft, makeProject(3)).status,
    'CONFLICT'
  );

  assert.throws(
    () =>
      assertApproveAllowed({
        isOfflineMode: true,
        hasUnsyncedDraft: false,
        localBaseRev: 2,
      }),
    (err: unknown) =>
      err instanceof PaydaApiError && err.code === 'OFFLINE_APPROVE_FORBIDDEN'
  );

  assert.throws(
    () =>
      assertApproveAllowed({
        isOfflineMode: false,
        hasUnsyncedDraft: true,
        localBaseRev: 2,
        serverRev: 2,
      }),
    (err: unknown) =>
      err instanceof PaydaApiError && err.code === 'OFFLINE_APPROVE_FORBIDDEN'
  );

  assert.throws(
    () =>
      assertApproveAllowed({
        isOfflineMode: false,
        hasUnsyncedDraft: false,
        localBaseRev: 2,
        serverRev: 3,
      }),
    (err: unknown) =>
      err instanceof PaydaApiError && err.code === 'REVISION_CONFLICT'
  );

  assert.doesNotThrow(() =>
    assertApproveAllowed({
      isOfflineMode: false,
      hasUnsyncedDraft: false,
      localBaseRev: 3,
      serverRev: 3,
    })
  );
});

test('Privacy logger redacts source text and PII, and terminology guard flags forbidden terms', () => {
  const sanitized = safeLogger.sanitizeForTest({
    project_id: 'proj-1',
    base_rev: 2,
    text: 'Gizli kaynak metni',
    raw_text: 'Ham metin',
    student_name: 'Ali',
    diagnosis: 'F81.0',
    parent_phone: '0555',
  }) as Record<string, unknown>;

  assert.equal(sanitized.project_id, 'proj-1');
  assert.equal(sanitized.text, '[REDACTED]');
  assert.equal(sanitized.raw_text, '[REDACTED]');
  assert.equal(sanitized.student_name, '[REDACTED]');
  assert.equal(sanitized.diagnosis, '[REDACTED]');
  assert.equal(sanitized.parent_phone, '[REDACTED]');

  assert.deepEqual(findForbiddenTerms('BEP öğrencisi için kolay F81 sorusu (%100 doğru)'), [
    'kolay',
    'BEP',
    'tanı kodu (ICD/F-kodu)',
    'yüzde yüz doğru',
  ]);

  assert.equal(
    formatCheckSummaryText({
      passed_count: 3,
      pending_teacher_review_count: 2,
      failed_count: 0,
    }),
    '3 kontrol geçti, 2 alan öğretmen incelemesi bekliyor'
  );
});

test('isLocalOnlyProjectId distinguishes offline local drafts from server projects', () => {
  assert.equal(isLocalOnlyProjectId('local-1734619000000'), true);
  assert.equal(isLocalOnlyProjectId('proj-abc12345'), false);
  assert.equal(isLocalOnlyProjectId(null), false);
  assert.equal(isLocalOnlyProjectId(undefined), false);
});

test('uploadFileSource forwards base_rev and contrast_preset in FormData', async () => {
  let capturedBody: BodyInit | null | undefined;
  let capturedUrl = '';
  const client = new PaydaApiClient({
    baseUrl: 'http://localhost:8000/api/v1',
    fetchImpl: async (input, init) => {
      if (String(input).endsWith('/capabilities')) return mobileCapabilities();
      capturedUrl = String(input);
      capturedBody = init?.body;
      return new Response(
        JSON.stringify({
          id: 'src-1',
          project_id: 'proj-1',
          kind: 'image',
          blocks: [],
          created_at: '2026-12-19T12:00:00Z',
        }),
        { status: 201 }
      );
    },
  });
  const api = createPaydaApi(client);

  await api.uploadFileSource('proj-1', {
    base_rev: 2,
    kind: 'image',
    uri: 'file:///tmp/sample.jpg',
    name: 'sample.jpg',
    mime_type: 'image/jpeg',
    size_bytes: 1024,
    page_count: 1,
    contrast_preset: 'document',
  });

  assert.equal(capturedUrl, 'http://localhost:8000/api/v1/projects/proj-1/sources');
  assert.ok(capturedBody instanceof FormData);
  assert.equal(capturedBody.get('base_rev'), '2');
  assert.equal(capturedBody.get('contrast_preset'), 'document');
  assert.equal(capturedBody.get('kind'), 'image');
});

test('switching to B cannot send or clear a pending A, even at the same revision', async () => {
  const store = new OfflineDraftStore(createMemoryStorage());
  const a = makeProject();
  const b = { ...a, id: 'proj-2' };
  const draft = await store.saveDraft(a, a.rev);
  let sent = false;
  const send = async () => { sent = true; return b; };
  assert.equal(reconcileDraftWithServer(draft, b).canProceedToOnlineSync, false);
  await assert.rejects(() => store.syncPending(b, draft, send));
  await assert.rejects(() => store.syncPending(b, { ...draft, project_id: b.id }, send));
  assert.equal(await store.syncPending(b, null, send), b);
  assert.equal(sent, false);
  assert.deepEqual(await store.getDraft(a.id), draft);
});

test('pending source survives conflict, disconnection, partial response and restart', async () => {
  const storage = createMemoryStorage();
  const store = new OfflineDraftStore(storage);
  const p = makeProject();
  p.sources.push({ id: 's', project_id: p.id, kind: 'text', created_at: p.created_at,
    blocks: [{ id: 'b', source_id: 's', text: 'Gönderilmemiş metin', order: 1, included: true, teacher_confirmed: true }] });
  const draft = await store.saveDraft(p, p.rev);
  for (const status of [409, 503]) {
    await assert.rejects(() => store.syncPending(p, draft, async () => { throw new Error(String(status)); }));
    assert.deepEqual(await new OfflineDraftStore(storage).getDraft(p.id), draft);
  }
  await assert.rejects(() => store.syncPending(p, draft, async () => makeProject(2)));
  assert.deepEqual(await store.getDraft(p.id), draft);
  const current = await store.syncPending(p, draft, async (snapshot, rev) => ({ ...snapshot, rev: rev + 1 }));
  assert.equal(current.rev, 2);
  assert.equal(current.sources[0].blocks[0].text, 'Gönderilmemiş metin');
  assert.equal(await store.getDraft(p.id), null);
});

test('newer edits made during sync are not cleared', async () => {
  const store = new OfflineDraftStore(createMemoryStorage());
  const p = makeProject();
  const draft = await store.saveDraft(p, p.rev);
  await assert.rejects(() => store.syncPending(p, draft, async () => {
    await store.saveDraft({ ...p, learning_goal: 'Yeni hedef' }, p.rev);
    return makeProject(2);
  }));
  assert.equal((await store.getDraft(p.id))?.project_snapshot.learning_goal, 'Yeni hedef');
});

test('physical USB connection hint uses configured loopback port only', () => {
  assert.ok(connectionHint('http://localhost:8000/api/v1').includes('adb reverse tcp:8000 tcp:8000'));
  assert.ok(connectionHint('http://127.0.0.1:9000').includes('tcp:9000'));
  assert.ok(!connectionHint('http://10.0.2.2:8000/api/v1').includes('adb reverse'));
});

test('generation trims goals and validates boundaries before sending HTTP', async () => {
  const sent: string[] = [];
  const api = createPaydaApi(new PaydaApiClient({ fetchImpl: async (input, init) => {
    if (String(input).endsWith("/capabilities")) return mobileCapabilities();
    sent.push(JSON.parse(String(init?.body)).learning_goal);
    return new Response('{}');
  }}));
  const send = (goal: string) => api.generateProject('proj-1', {
    learning_goal: '  ' + goal + '  ', base_rev: 1, support_preferences: makeProject().support_preferences,
  });
  for (const length of [4, 801]) await assert.rejects(() => send('a'.repeat(length)));
  for (const length of [5, 800]) await send('a'.repeat(length));
  assert.deepEqual(sent, ['a'.repeat(5), 'a'.repeat(800)]);
});

test('sync rejects a response for another project and unconfirmed support choices', async () => {
  const store = new OfflineDraftStore(createMemoryStorage());
  const p = makeProject();
  const draft = await store.saveDraft(p, p.rev);
  await assert.rejects(() => store.syncPending(p, draft, async () => ({ ...makeProject(2), id: 'other' })));
  const partial = makeProject(2);
  partial.support_preferences.supported.hints = false;
  await assert.rejects(() => store.syncPending(p, draft, async () => partial));
  assert.deepEqual(await store.getDraft(p.id), draft);
});

test('a local-only draft may receive a permanent id after server acknowledgement', async () => {
  const store = new OfflineDraftStore(createMemoryStorage());
  const p = { ...makeProject(0), id: 'local-7' };
  const draft = await store.saveDraft(p, p.rev);
  const server = await store.syncPending(p, draft, async (snapshot, rev) => {
    assert.equal(snapshot.id, p.id);
    assert.equal(rev, 0);
    return makeProject(1);
  });
  assert.equal(await store.getActiveProjectId(), server.id);
  assert.equal(await store.getDraft(p.id), null);
});


test('retry after response loss reuses the operation and copying keeps the original', async () => {
  const storage = createMemoryStorage();
  const store = new OfflineDraftStore(storage);
  const project = makeProject();
  const draft = await store.saveDraft(project, 1);
  const ops: (string | undefined)[] = [];
  await assert.rejects(() => store.syncPending(project, draft, async (_, __, id) => {
    ops.push(id);
    throw new Error('response lost');
  }));
  const reopened = new OfflineDraftStore(storage);
  const copy = await reopened.saveConflictCopy(project);
  assert.equal(copy.base_rev, 0);
  assert.ok(copy.operation_id !== draft.operation_id);
  assert.ok(await reopened.getDraft(project.id));
  await reopened.syncPending(project, null, async (p, rev, id) => {
    ops.push(id);
    return { ...p, rev: rev + 1 };
  });
  assert.ok(ops[0]);
  assert.equal(ops[0], ops[1]);
  assert.equal(await reopened.getActiveProjectId(), copy.project_id);
});


test('all pending projects survive restart independently of active project and recent limit', async () => {
  const storage = createMemoryStorage();
  const store = new OfflineDraftStore(storage);
  for (let i = 0; i < 7; i++) await store.saveDraft({ ...makeProject(0), id: 'local-' + i }, 0);
  const reopened = new OfflineDraftStore(storage);
  const all = await reopened.listPending();
  assert.equal(all.length, 7);
  const b = (await reopened.getDraft('local-6'))!;
  await reopened.syncPending(b.project_snapshot, b, async p => ({ ...p, id: 'server-6', rev: 1 }));
  assert.equal((await reopened.listPending()).length, 6);
  assert.ok(await reopened.getDraft('local-0'));
});


test('wrong service never receives an offline draft or project mutation', async () => {
  for (const service of [{ service: 'payda-web' }, { service: 'payda-mobile', capabilities: [] }]) {
    const calls: string[] = [];
    const api = createPaydaApi(new PaydaApiClient({ fetchImpl: async (input, init) => {
      calls.push(String(input));
      assert.ok(!init?.body);
      return new Response(JSON.stringify(service));
    }}));
    await assert.rejects(() => api.syncDraft(makeProject(), 1), err =>
      err instanceof PaydaApiError && err.code === 'WRONG_SERVICE');
    await assert.rejects(() => api.listProjects(), err =>
      err instanceof PaydaApiError && err.code === 'WRONG_SERVICE');
    await assert.rejects(() => api.getProject('proj-1'), err =>
      err instanceof PaydaApiError && err.code === 'WRONG_SERVICE');
    assert.equal(calls.length, 3);
    assert.ok(calls.every(url => url.endsWith('/api/v1/capabilities')));
  }
});

test('mobile API shows only its host and rejects invalid destinations before sending data', async () => {
  assert.equal(mobileServer('http://192.168.1.5:8000/api/v1/'), '192.168.1.5:8000');
  assert.equal(mobileServer('https://school.test/payda/api/v1'), 'school.test');
  for (const baseUrl of ['https://user:key@school.test/api/v1','https://school.test/api/v1?token=x',
    'http://localhost:8000','file:///api/v1', 'invalid']) {
    assert.equal(mobileServer(baseUrl), null);
    let sent = false;
    const client = new PaydaApiClient({baseUrl, fetchImpl: async () => { sent = true; return new Response(); }});
    await assert.rejects(() => client.request({method:'GET',path:'/projects'}), (e: unknown) => e instanceof PaydaApiError && e.code === 'WRONG_SERVICE');
    assert.equal(sent, false);
  }
});
