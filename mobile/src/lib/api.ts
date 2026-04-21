import { router } from "expo-router";
import {
  createAdminApi,
  createApiClient,
  createAuthApi,
  createBlockersApi,
  createCalendarApi,
  createDepartmentsApi,
  createDevicesApi,
  createNotificationPoliciesApi,
  createNotificationsApi,
  createRecurrencesApi,
  createReportsApi,
  createSavedViewsApi,
  createTasksApi,
  createUsersApi,
  type TokenAdapter,
} from "@hokimiyat/shared/api";
import {
  clearTokens,
  getAccessTokenSync,
  getRefreshTokenSync,
  setTokens,
} from "./storage";

const API_BASE = process.env.EXPO_PUBLIC_API_URL || "http://localhost/api/v1";

const mobileAdapter: TokenAdapter = {
  getBaseURL: () => API_BASE,
  getAccessToken: () => getAccessTokenSync(),
  getRefreshToken: () => getRefreshTokenSync(),
  setTokens: (access, refresh) => setTokens(access, refresh),
  clearTokens: () => clearTokens(),
  onUnauthorized: () => {
    router.replace("/login");
  },
};

export const api = createApiClient(mobileAdapter);
export const authApi = createAuthApi(api);
export const tasksApi = createTasksApi(api);
export const blockersApi = createBlockersApi(api);
export const notificationsApi = createNotificationsApi(api);
export const devicesApi = createDevicesApi(api);
export const usersApi = createUsersApi(api);
export const departmentsApi = createDepartmentsApi(api);
export const savedViewsApi = createSavedViewsApi(api);
export const recurrencesApi = createRecurrencesApi(api);
export const calendarApi = createCalendarApi(api);
export const reportsApi = createReportsApi(api);
export const notificationPoliciesApi = createNotificationPoliciesApi(api);
export const adminApi = createAdminApi(api);
