import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";
import Cookies from "js-cookie";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api/v1";

export const api = axios.create({
  baseURL: API_BASE,
  timeout: 30_000,
  headers: { "Content-Type": "application/json" },
});

// Attach access token (unless caller set Authorization explicitly, e.g. bootstrap flow)
api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (config.headers.Authorization) return config;
  const token = Cookies.get("access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Auto-refresh on 401
let refreshing = false;
let refreshQueue: Array<(token: string) => void> = [];

const AUTH_ENDPOINTS = ["/auth/login", "/auth/refresh", "/auth/2fa/setup", "/auth/2fa/verify"];

api.interceptors.response.use(
  (res) => res,
  async (error: AxiosError) => {
    const original = error.config as InternalAxiosRequestConfig & {
      _retry?: boolean;
    };

    const isAuthCall = original?.url && AUTH_ENDPOINTS.some((p) => original.url!.includes(p));

    if (error.response?.status === 401 && !original._retry && !isAuthCall) {
      original._retry = true;

      if (refreshing) {
        return new Promise((resolve) => {
          refreshQueue.push((token: string) => {
            original.headers.Authorization = `Bearer ${token}`;
            resolve(api(original));
          });
        });
      }

      refreshing = true;
      const refreshToken = Cookies.get("refresh_token");

      if (!refreshToken) {
        window.location.href = "/login";
        return Promise.reject(error);
      }

      try {
        const { data } = await axios.post(`${API_BASE}/auth/refresh`, {
          refresh_token: refreshToken,
        });
        Cookies.set("access_token", data.access_token, { expires: 1 / 24 }); // 1 hour
        Cookies.set("refresh_token", data.refresh_token, { expires: 30 });

        refreshQueue.forEach((cb) => cb(data.access_token));
        refreshQueue = [];

        original.headers.Authorization = `Bearer ${data.access_token}`;
        return api(original);
      } catch {
        Cookies.remove("access_token");
        Cookies.remove("refresh_token");
        window.location.href = "/login";
        return Promise.reject(error);
      } finally {
        refreshing = false;
      }
    }

    return Promise.reject(error);
  },
);

// API helpers
export const authApi = {
  login: (email: string, password: string, totp_code?: string) =>
    api.post("/auth/login", { email, password, totp_code }),
  logout: (refresh_token: string) =>
    api.post("/auth/logout", { refresh_token }),
  // Bootstrap-scoped calls — pass the one-shot bootstrap_token explicitly
  setup2fa: (bootstrap_token: string) =>
    api.post("/auth/2fa/setup", null, {
      headers: { Authorization: `Bearer ${bootstrap_token}` },
    }),
  verify2fa: (bootstrap_token: string, totp_code: string) =>
    api.post(
      "/auth/2fa/verify",
      { totp_code },
      { headers: { Authorization: `Bearer ${bootstrap_token}` } },
    ),
};

export const tasksApi = {
  list: (params?: Record<string, unknown>) => api.get("/tasks", { params }),
  get: (id: string) => api.get(`/tasks/${id}`),
  create: (data: unknown) => api.post("/tasks", data),
  update: (id: string, data: unknown) => api.patch(`/tasks/${id}`, data),
  updateStatus: (id: string, status: string, comment?: string) =>
    api.post(`/tasks/${id}/status`, { status, comment }),
  updateAssignees: (
    id: string,
    data: { assignee_ids: string[]; responsible_assignee_id?: string },
  ) => api.patch(`/tasks/${id}/assignees`, data),
  workloadCheck: (userIds: string[], excludeTaskId?: string) =>
    api.get("/tasks/workload-check", {
      params: { user_ids: userIds, exclude_task_id: excludeTaskId },
      paramsSerializer: {
        indexes: null, // repeated ?user_ids=a&user_ids=b
      },
    }),
  history: (id: string) => api.get(`/tasks/${id}/history`),
  historyCanView: (id: string) => api.get(`/tasks/${id}/history/can-view`),
  listHistoryGrants: (id: string) => api.get(`/tasks/${id}/history/grants`),
  createHistoryGrant: (
    id: string,
    data: { grantee_type: "user" | "role"; grantee_id: string },
  ) => api.post(`/tasks/${id}/history/grants`, data),
  deleteHistoryGrant: (id: string, grantId: string) =>
    api.delete(`/tasks/${id}/history/grants/${grantId}`),
};

export const blockersApi = {
  create: (data: unknown) => api.post("/blockers", data),
  resolve: (id: string) => api.post(`/blockers/${id}/resolve`),
};

export const notificationsApi = {
  list: (params?: Record<string, unknown>) =>
    api.get("/notifications", { params }),
  markRead: (id: string) => api.post(`/notifications/${id}/read`),
  markAllRead: () => api.post("/notifications/read-all"),
};

export const usersApi = {
  list: (params?: Record<string, unknown>) => api.get("/users", { params }),
  me: () => api.get("/users/me"),
};

export const departmentsApi = {
  list: () => api.get("/departments"),
  tree: () => api.get("/departments/tree"),
};

export const savedViewsApi = {
  list: (scope?: string) =>
    api.get("/saved-views", { params: scope ? { scope } : undefined }),
  create: (data: { name: string; scope?: string; config: unknown }) =>
    api.post("/saved-views", data),
  update: (id: string, data: { name?: string; config?: unknown }) =>
    api.patch(`/saved-views/${id}`, data),
  remove: (id: string) => api.delete(`/saved-views/${id}`),
};

export const recurrencesApi = {
  list: (params?: { active?: boolean }) =>
    api.get("/recurrences", { params }),
  get: (id: string) => api.get(`/recurrences/${id}`),
  create: (data: {
    name: string;
    description?: string;
    cron_expr: string;
    timezone?: string;
    template_task_id: string;
    deadline_offset_hours?: number;
    active?: boolean;
  }) => api.post("/recurrences", data),
  update: (
    id: string,
    data: {
      name?: string;
      description?: string;
      cron_expr?: string;
      timezone?: string;
      deadline_offset_hours?: number;
      active?: boolean;
    },
  ) => api.patch(`/recurrences/${id}`, data),
  remove: (id: string) => api.delete(`/recurrences/${id}`),
  runNow: (id: string) => api.post(`/recurrences/${id}/run-now`),
};

export const calendarApi = {
  overlap: (params: {
    user_id: string;
    from: string;
    to: string;
    exclude_task_id?: string;
  }) => api.get("/calendar/overlap", { params }),
  workConfig: (deptId?: string) =>
    api.get("/calendar/work-config", {
      params: deptId ? { department_id: deptId } : undefined,
    }),
  holidays: (deptId?: string) =>
    api.get("/calendar/holidays", {
      params: deptId ? { department_id: deptId } : undefined,
    }),
};

export const reportsApi = {
  kpi: (params: { from: string; to: string; department_id?: string }) =>
    api.get("/reports/kpi/export", { params: { ...params, format: "json" } }),
  exportXlsx: (params: { from: string; to: string; department_id?: string }) =>
    api.get("/reports/kpi/export", {
      params: { ...params, format: "xlsx" },
      responseType: "blob",
    }),
};

export const notificationPoliciesApi = {
  list: () => api.get("/admin/notification-policies"),
  get: (eventType: string) =>
    api.get(`/admin/notification-policies/${eventType}`),
  upsert: (
    eventType: string,
    data: {
      enabled: boolean;
      priority: "high" | "normal" | "low";
      ttl_seconds: number;
      android_channel_id?: string | null;
      ios_interruption_level:
        | "active"
        | "passive"
        | "time_sensitive"
        | "critical";
      require_biometric_unlock: boolean;
      quiet_hours_start?: number | null;
      quiet_hours_end?: number | null;
      quiet_hours_respect: boolean;
    },
  ) => api.put(`/admin/notification-policies/${eventType}`, data),
};

export const adminApi = {
  getSystemConfig: () => api.get("/admin/system-config"),
  updateSystemConfig: (data: {
    work_start_hour: number;
    work_end_hour: number;
    work_days: number[];
    timezone: string;
  }) => api.put("/admin/system-config", data),
  listHolidays: () => api.get("/admin/holidays"),
  createHoliday: (data: { holiday_date: string; name: string; is_recurring?: boolean }) =>
    api.post("/admin/holidays", data),
  deleteHoliday: (id: string) => api.delete(`/admin/holidays/${id}`),
};
