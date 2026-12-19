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
  run: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const db = await openDatabase();
  return new Promise<T>((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const request = run(tx.objectStore(STORE));
    tx.oncomplete = () => resolve(request.result);
    tx.onabort = () =>
      reject(tx.error ?? new Error("Taslak işlemi tamamlanamadı."));
  });
}

export async function listDrafts(): Promise<Draft[]> {
  const drafts = await transaction<Draft[]>("readonly", (store) =>
    store.getAll(),
  );
  return drafts.sort((a, b) => b.updatedAt - a.updatedAt);
}

export async function getDraft(id: string): Promise<Draft | undefined> {
  return transaction("readonly", (store) => store.get(id));
}

export async function deleteDraft(id: string): Promise<void> {
  await transaction("readwrite", (store) => store.delete(id));
}

export async function putDraft(draft: Draft): Promise<void> {
  // Compare and update in one transaction so an older queued save cannot
  // replace a newer draft that another window already committed.
  await transaction("readwrite", (store) => {
    const lookup = store.get(draft.id);
    lookup.onsuccess = () => {
      const previous: Draft | undefined = lookup.result;
      if (previous && previous.updatedAt > draft.updatedAt) {
        store.transaction.abort();
        return;
      }
      store.put(draft);
    };
    return lookup;
  });
}
