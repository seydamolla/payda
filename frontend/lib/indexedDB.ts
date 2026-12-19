import type { Draft } from "./types";

const DATABASE = "payda-local";
const STORE = "drafts";
let opening: Promise<IDBDatabase> | undefined;

function openDatabase(): Promise<IDBDatabase> {
  if (opening) return opening;
  const result = new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    let blocked = false;
    request.onupgradeneeded = () => {
      request.result.createObjectStore(STORE, { keyPath: "id" });
    };
    request.onerror = () => reject(request.error);
    request.onblocked = () => {
      blocked = true;
      reject(new Error("PAYDA'nın diğer sekmelerini kapatıp tekrar deneyin."));
    };
    request.onsuccess = () => {
      const db = request.result;
      if (blocked) {
        db.close();
        return;
      }
      const close = () => {
        if (opening === result) opening = undefined;
        db.close();
      };
      db.onversionchange = close;
      db.onclose = close;
      resolve(db);
    };
  });
  opening = result;
  result.catch(() => {
    if (opening === result) opening = undefined;
  });
  return result;
}

// A successful request can still be rolled back, for example on quota failure.
// Report success only after the transaction commits.
async function transaction<T>(
  mode: IDBTransactionMode,
  run: (
    store: IDBObjectStore,
    abort: (reason: unknown) => void,
  ) => IDBRequest<T>,
): Promise<T> {
  const db = await openDatabase();
  return new Promise<T>((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    let failure: unknown;
    const request = run(tx.objectStore(STORE), (reason) => {
      failure = reason;
      tx.abort();
    });
    tx.onerror = (event) => {
      failure ??= (event.target as IDBRequest).error;
    };
    tx.oncomplete = () => resolve(request.result);
    tx.onabort = () =>
      reject(failure ?? tx.error ?? new Error("Taslak işlemi tamamlanamadı."));
  });
}

// Some WebKit storage modes cannot persist File/Blob objects. Keep the
// original schema readable and rehydrate the byte representation on open.
type RecordDraft = Draft & { fileBytes?: ArrayBuffer; fileType?: string };
let useBytes = false;
function restore({ fileBytes, fileType, ...draft }: RecordDraft): Draft {
  if (fileBytes) draft.file = new Blob([fileBytes], { type: fileType });
  return draft;
}

export async function listDrafts(): Promise<Draft[]> {
  const drafts = await transaction<RecordDraft[]>("readonly", (store) =>
    store.getAll(),
  );
  return drafts.map(restore).sort((a, b) => b.updatedAt - a.updatedAt);
}

export async function getDraft(id: string): Promise<Draft | undefined> {
  const record = await transaction<RecordDraft | undefined>(
    "readonly",
    (store) => store.get(id),
  );
  return record && restore(record);
}

export async function deleteDraft(id: string): Promise<void> {
  await transaction("readwrite", (store) => store.delete(id));
}

export async function putDraft(draft: Draft): Promise<void> {
  if (!draft.file) return save(draft);
  if (!useBytes) {
    try {
      await save(draft);
      return;
    } catch (e) {
      if (
        !(e instanceof DOMException) ||
        !["UnknownError", "DataCloneError", "AbortError"].includes(e.name)
      )
        throw e;
    }
  }
  const { file, ...fields } = draft;
  await save({
    ...fields,
    fileType: file.type,
    fileBytes: await file.arrayBuffer(),
  });
  useBytes = true;
}

async function save(draft: RecordDraft) {
  // Compare and update in one transaction so an older queued save cannot
  // replace a newer draft that another window already committed.
  await transaction("readwrite", (store, abort) => {
    const lookup = store.get(draft.id);
    lookup.onsuccess = () => {
      const previous: Draft | undefined = lookup.result;
      if (previous && previous.updatedAt > draft.updatedAt) {
        abort(
          new Error("Taslak başka bir sekmede değişti. Güncel kaydı açın."),
        );
        return;
      }
      try {
        store.put(draft);
      } catch (error) {
        abort(error);
      }
    };
    return lookup;
  });
}
