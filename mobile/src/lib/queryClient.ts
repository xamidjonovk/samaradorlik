import { QueryClient, type Query } from "@tanstack/react-query";
import { createAsyncStoragePersister } from "@tanstack/query-async-storage-persister";
import AsyncStorage from "@react-native-async-storage/async-storage";
import type { PersistQueryClientOptions } from "@tanstack/react-query-persist-client";

const ONE_DAY_MS = 24 * 60 * 60 * 1000;

const PERSISTED_ROOT_KEYS = new Set([
  "tasks",
  "task",
  "departments",
  "workConfig",
]);

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: ONE_DAY_MS,
      retry: 1,
      refetchOnWindowFocus: false,
      refetchOnReconnect: true,
    },
  },
});

export const asyncStoragePersister = createAsyncStoragePersister({
  storage: AsyncStorage,
  key: "hokimiyat:query-cache:v1",
  throttleTime: 1_000,
});

function shouldDehydrateQuery(query: Query): boolean {
  if (query.state.status !== "success") return false;
  const root = query.queryKey[0];
  return typeof root === "string" && PERSISTED_ROOT_KEYS.has(root);
}

export const persistOptions: Omit<PersistQueryClientOptions, "queryClient"> = {
  persister: asyncStoragePersister,
  maxAge: ONE_DAY_MS,
  buster: "v1",
  dehydrateOptions: { shouldDehydrateQuery },
};

export async function clearPersistedQueryCache(): Promise<void> {
  await asyncStoragePersister.removeClient();
  queryClient.clear();
}
