export type User = {
  id: string; email: string; username: string; display_name: string;
  role: string; status: string; theme: string; background_pref: string; timezone: string; locale: string;
  signal_account?: string | null; llm_provider?: string; llm_model?: string | null;
};
export type LlmSettings = { provider: string; providers: string[]; model: string; default_model: string; models: string[]; models_ok: boolean; models_error: string };

export type SignalLinkStatus = { ok?: boolean; status: string; linked?: boolean; uri?: string | null; message?: string; device_name?: string; profile_dir_configured?: boolean; signal_cli_available?: boolean };
export type Task = {
  id: string; user_id: string; title: string; description: string; task_type: string; status: string;
  action_type: string; action_params_json: any; notify_channels_json: any; connection_refs_json: any;
  secret_keys?: string[]; created_at: string; updated_at: string; schedule: any | null;
};
export type TaskRun = {
  id: string; task_id: string; user_id: string; status: string; trigger: string; attempts: number; max_attempts: number;
  started_at?: string|null; finished_at?: string|null; result_summary?: string|null; result_full?: string|null; error_text?: string|null; notify_status_json?: any; created_at: string;
};

const TOKEN_KEY = 'asystent_token';
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t: string) => localStorage.setItem(TOKEN_KEY, t);
export const clearToken = () => localStorage.removeItem(TOKEN_KEY);

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = { 'Content-Type': 'application/json', ...(init.headers as any || {}) };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const res = await fetch(path, { ...init, headers });
  if (!res.ok) {
    const text = await res.text();
    let msg = `${res.status}`;
    try { const j = JSON.parse(text); msg = j.detail || j.error || JSON.stringify(j); } catch { msg = text || msg; }
    throw new Error(msg);
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return text ? JSON.parse(text) as T : (undefined as T);
}

export type CodeResponse = { ok: boolean; message: string; expires_in_minutes: number; dev_code?: string | null };

export const api = {
  login: (login: string, password: string) => req<{access_token:string;token_type:string}>('/api/auth/login', {method:'POST', body: JSON.stringify({login,password})}),
  registerRequest: (data: any) => req<CodeResponse>('/api/auth/register/request', {method:'POST', body: JSON.stringify(data)}),
  registerVerify: (email: string, code: string) => req<User>('/api/auth/register/verify', {method:'POST', body: JSON.stringify({email,code})}),
  registerResend: (email: string) => req<CodeResponse>('/api/auth/register/resend', {method:'POST', body: JSON.stringify({email})}),
  adminListUsers: (status?: string) => req<User[]>('/api/auth/admin/users' + (status ? `?status_filter=${encodeURIComponent(status)}` : '')),
  adminSetStatus: (id: string, status: string) => req<User>(`/api/auth/admin/users/${id}/status`, {method:'PATCH', body: JSON.stringify({status})}),
  adminSetRole: (id: string, role: 'admin'|'user') => req<User>(`/api/auth/admin/users/${id}/role`, {method:'PATCH', body: JSON.stringify({role})}),
  adminDeleteUser: (id: string) => req<{ok:boolean}>(`/api/auth/admin/users/${id}`, {method:'DELETE'}),
  me: () => req<User>('/api/auth/me'),
  updateProfile: (data: any) => req<User>('/api/auth/me', {method:'PATCH', body: JSON.stringify(data)}),
  changePassword: (current_password: string, new_password: string) => req<{ok:boolean;message:string}>('/api/auth/me/password', {method:'POST', body: JSON.stringify({current_password,new_password})}),
  requestEmailChange: (new_email: string, current_password: string) => req<CodeResponse>('/api/auth/me/email/request', {method:'POST', body: JSON.stringify({new_email,current_password})}),
  resendEmailChange: (new_email: string) => req<CodeResponse>('/api/auth/me/email/resend', {method:'POST', body: JSON.stringify({new_email})}),
  verifyEmailChange: (new_email: string, code: string) => req<{ok:boolean;message:string}>('/api/auth/me/email/verify', {method:'POST', body: JSON.stringify({new_email,code})}),
  deleteAccount: (password: string) => req<{ok:boolean}>('/api/auth/me/delete', {method:'POST', body: JSON.stringify({password})}),
  listTasks: () => req<Task[]>('/api/tasks'),
  createTask: (data: any) => req<Task>('/api/tasks', {method:'POST', body: JSON.stringify(data)}),
  updateTask: (id: string, data: any) => req<Task>(`/api/tasks/${id}`, {method:'PUT', body: JSON.stringify(data)}),
  deleteTask: (id: string) => req<{ok:boolean}>(`/api/tasks/${id}`, {method:'DELETE'}),
  runTask: (id: string) => req<TaskRun>(`/api/tasks/${id}/run`, {method:'POST'}),
  listRuns: (id: string) => req<TaskRun[]>(`/api/tasks/${id}/runs`),
  chat: (message: string, mode='chat') => req<{ok:boolean;reply:string;error:string}>('/api/ai/chat', {method:'POST', body: JSON.stringify({message, mode})}),
  assessTask: (data: any) => req<{ok:boolean;feasible:boolean|null;risk:string;notes:string[];summary:string;error:string}>('/api/ai/assess-task', {method:'POST', body: JSON.stringify(data)}),
  getSettings: () => req<User>('/api/settings/me'),
  updateSettings: (data: any) => req<User>('/api/settings/me', {method:'PUT', body: JSON.stringify(data)}),
  getLlmSettings: (provider?: string) => req<LlmSettings>('/api/settings/llm' + (provider ? `?provider=${encodeURIComponent(provider)}` : '')),
  signalStatus: () => req<SignalLinkStatus>('/api/settings/signal/status'),
  signalLinkStart: (force=false) => req<SignalLinkStatus>('/api/settings/signal/link/start', {method:'POST', body: JSON.stringify({force})}),
};
