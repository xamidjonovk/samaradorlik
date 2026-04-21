import * as SecureStore from "expo-secure-store";
import type { User } from "@hokimiyat/shared/types";

const ACCESS_KEY = "access_token";
const REFRESH_KEY = "refresh_token";
const USER_ID_KEY = "user_id";
const USER_KEY = "user";
const BIOMETRIC_PREF_KEY = "biometric_enabled";

let accessCache: string | null = null;
let refreshCache: string | null = null;
let userIdCache: string | null = null;
let userCache: User | null = null;
let biometricCache = false;
let primed = false;

export async function primeTokenCache(): Promise<void> {
  if (primed) return;
  const [access, refresh, userId, userJson, bio] = await Promise.all([
    SecureStore.getItemAsync(ACCESS_KEY),
    SecureStore.getItemAsync(REFRESH_KEY),
    SecureStore.getItemAsync(USER_ID_KEY),
    SecureStore.getItemAsync(USER_KEY),
    SecureStore.getItemAsync(BIOMETRIC_PREF_KEY),
  ]);
  accessCache = access;
  refreshCache = refresh;
  userIdCache = userId;
  userCache = userJson ? (JSON.parse(userJson) as User) : null;
  biometricCache = bio === "1";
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

export async function setUser(user: User): Promise<void> {
  userCache = user;
  userIdCache = user.id;
  await Promise.all([
    SecureStore.setItemAsync(USER_KEY, JSON.stringify(user)),
    SecureStore.setItemAsync(USER_ID_KEY, user.id),
  ]);
}

export function getUserSync(): User | null {
  return userCache;
}

export function getBiometricPrefSync(): boolean {
  return biometricCache;
}

export async function setBiometricPref(enabled: boolean): Promise<void> {
  biometricCache = enabled;
  await SecureStore.setItemAsync(BIOMETRIC_PREF_KEY, enabled ? "1" : "0");
}

export async function clearTokens(): Promise<void> {
  accessCache = null;
  refreshCache = null;
  userIdCache = null;
  userCache = null;
  await Promise.all([
    SecureStore.deleteItemAsync(ACCESS_KEY),
    SecureStore.deleteItemAsync(REFRESH_KEY),
    SecureStore.deleteItemAsync(USER_ID_KEY),
    SecureStore.deleteItemAsync(USER_KEY),
  ]);
}
