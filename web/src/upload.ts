import { useSyncExternalStore } from "react";
import { api, type Info } from "./api";

/** Files on their way to a set. Kept outside any page, so moving from the front page into the set doesn't stop them. */
export interface Sending { set: string; names: string[]; sent: number; error: string }
let now: Sending | null = null;
const listeners = new Set<() => void>();
const put = (x: Sending | null) => { now = x; listeners.forEach((f) => f()); };
export const useSending = () => useSyncExternalStore((f) => { listeners.add(f); return () => { listeners.delete(f); }; }, () => now);

/** Send files one by one. `onFirst` runs as soon as one is in, which is when there is something to watch. */
export async function send(set: string, files: File[], info: Info | null, onFirst?: () => void, had = 0): Promise<void> {
  put({ set, names: files.map((f) => f.name), sent: 0, error: "" });
  const room = Math.max(0, (info?.max_documents ?? 10) - had);
  const list = files.slice(0, room);
  try {
    if (!list.length) throw new Error(`A set can hold ${info?.max_documents ?? 10} documents.`);
    for (const [i, f] of list.entries()) {
      await api.upload(set, f, info, i, list.length);
      put({ ...now!, sent: i + 1 });
      if (!i) onFirst?.();
    }
    if (list.length < files.length) put({ ...now!, error: `Only ${room} more ${room === 1 ? "document fits" : "documents fit"} in this set, so the rest were left out.` });
    else put(null);
  } catch (e) {
    put({ ...now!, error: (e as Error).message });
    if (!now!.sent) throw e;
  }
}
export const clearSending = () => put(null);
