import * as SecureStore from "expo-secure-store";

const ACCESS_KEY = "access_token";
const REFRESH_KEY = "refresh_token";
const USER_ID_KEY = "user_id";

let accessCache: string | null = null;
let refreshCache: string | null = null;
let userIdCache: string | null = null;
let primed = false;

export async function primeTokenCache(): Promise<void> {
  if (primed) return;
  const [access, refresh, userId] = await Promise.all([
    SecureStore.getItemAsync(ACCESS_KEY),
    SecureStore.getItemAsync(REFRESH_KEY),
    SecureStore.getItemAsync(USER_ID_KEY),
  ]);
  accessCache = access;
  refreshCache = refresh;
  userIdCache = userId;
  primed = true;
}

export function getAccessTokenSync(): string | null {
  return accessCache;
}

export function getRefreshTokenSync(): string | null {
  return refreshCache;
}

export function getUserIdSync(): string | null {
  return userIdCache;
}

export async function setTokens(access: string, refresh: string): Promise<void> {
  accessCache = access;
  refreshCache = refresh;
  await Promise.all([
    SecureStore.setItemAsync(ACCESS_KEY, access),
    SecureStore.setItemAsync(REFRESH_KEY, refresh),
  ]);
}

export async function setUserId(userId: string): Promise<void> {
  userIdCache = userId;
  await SecureStore.setItemAsync(USER_ID_KEY, userId);
}

export async function clearTokens(): Promise<void> {
  accessCache = null;
  refreshCache = null;
  userIdCache = null;
  await Promise.all([
    SecureStore.deleteItemAsync(ACCESS_KEY),
    SecureStore.deleteItemAsync(REFRESH_KEY),
    SecureStore.deleteItemAsync(USER_ID_KEY),
  ]);
}
