import React, { useEffect, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { Routes, Route, Link, useNavigate, Navigate } from 'react-router-dom'
import { api, clearToken, getToken, setToken, Task, TaskRun, User } from './api'
import { I18nProvider, useI18n } from './i18n'

function useAuth() {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  async function refresh() {
    try {
      if (!getToken()) { setUser(null); return null; }
      const me = await api.me()
      setUser(me)
      return me
    } catch {
      clearToken(); setUser(null); return null
    } finally { setLoading(false) }
  }
  useEffect(() => { refresh() }, [])
  return { user, setUser, loading, refresh }
}

function applyTheme(user: User | null) {
  const theme = user?.theme || localStorage.getItem('theme') || 'system'
  const bg = user?.background_pref || localStorage.getItem('bg') || 'default'
  const resolved = theme === 'system' ? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light') : theme
  document.documentElement.setAttribute('data-theme', resolved)
  document.body.className = ''
  if (bg && bg !== 'default') document.body.classList.add(`bg-${bg}`)
}

export function App() {
  const auth = useAuth()
  useEffect(() => { applyTheme(auth.user) }, [auth.user])
  function logout() {
    clearToken(); auth.setUser(null); applyTheme(null)
  }
  const locale = auth.user?.locale || localStorage.getItem('locale') || 'en'
  if (auth.loading) return <I18nProvider locale={locale}><div className="container"><p>Loading...</p></div></I18nProvider>
  return (
    <I18nProvider locale={locale}>
      <div className="app">
        {auth.user && <Topbar user={auth.user} onLogout={logout} />}
        <div className="container">
          <Routes>
            <Route path="/login" element={auth.user ? <Navigate to="/" /> : <LoginPage onAuthed={async () => { await auth.refresh() }} />} />
            <Route path="/" element={auth.user ? <Dashboard /> : <Navigate to="/login" />} />
            <Route path="/tasks/new" element={auth.user ? <NewTaskPage user={auth.user} /> : <Navigate to="/login" />} />
            <Route path="/tasks/:id" element={auth.user ? <TaskDetail /> : <Navigate to="/login" />} />
            <Route path="/chat" element={auth.user ? <ChatPage user={auth.user} /> : <Navigate to="/login" />} />
            <Route path="/settings" element={auth.user ? <SettingsPage user={auth.user} onSaved={auth.refresh} /> : <Navigate to="/login" />} />
            <Route path="/profile" element={auth.user ? <ProfilePage user={auth.user} onSaved={auth.refresh} onLogout={logout} /> : <Navigate to="/login" />} />
            <Route path="/admin/users" element={auth.user ? (auth.user.role === 'admin' ? <AdminUsersPage currentUser={auth.user} /> : <Navigate to="/" />) : <Navigate to="/login" />} />
          </Routes>
        </div>
      </div>
    </I18nProvider>
  )
}

function Topbar({ user, onLogout }: { user: User; onLogout: () => void }) {
  const { t } = useI18n()
  return (
    <div className="topbar">
      <div className="brand">{t('app.name')}</div>
      <div className="nav">
        <Link to="/"><button>{t('nav.tasks')}</button></Link>
        <Link to="/chat"><button>{t('nav.chat')}</button></Link>
        <Link to="/settings"><button>{t('nav.settings')}</button></Link>
        <Link to="/profile"><button>{t('nav.profile')}</button></Link>
        {user.role === 'admin' && <Link to="/admin/users"><button>{t('nav.users')}</button></Link>}
      </div>
      <div className="row small muted">
        <span>{user.display_name} ({user.role})</span>
        <button onClick={onLogout}>{t('nav.logout')}</button>
      </div>
    </div>
  )
}

function LoginPage({ onAuthed }: { onAuthed: () => Promise<void> }) {
  const { t, locale, setLocale } = useI18n()
  const [mode, setMode] = useState<'login'|'register'|'verify'>('login')
  const [login, setLogin] = useState('')
  const [password, setPassword] = useState('')
  const [email, setEmail] = useState('')
  const [username, setUsername] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [code, setCode] = useState('')
  const [pendingEmail, setPendingEmail] = useState('')
  const [devCode, setDevCode] = useState('')
  const [cooldown, setCooldown] = useState(0)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const nav = useNavigate()

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = setTimeout(() => setCooldown(c => Math.max(0, c - 1)), 1000)
    return () => clearTimeout(timer)
  }, [cooldown])

  function switchMode(next: 'login'|'register') {
    setMode(next); setErr(''); setMsg(''); setDevCode('')
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg('')
    try {
      if (mode === 'login') {
        const r = await api.login(login, password)
        setToken(r.access_token)
        await onAuthed()
        nav('/')
      } else if (mode === 'register') {
        const r = await api.registerRequest({ email, username, display_name: displayName, password })
        setPendingEmail(email)
        setMode('verify')
        setCode('')
        setDevCode(r.dev_code || '')
        setMsg(t('login.code_sent_to', {email}))
        setCooldown(60)
      } else {
        await api.registerVerify(pendingEmail, code)
        setMsg(t('login.created_pending'))
        setMode('login')
        setLogin(pendingEmail)
        setPassword('')
        setDevCode('')
      }
    } catch (e: any) { setErr(e.message || 'Błąd') }
  }

  async function resend() {
    setErr(''); setMsg('')
    try {
      const r = await api.registerResend(pendingEmail)
      setDevCode(r.dev_code || '')
      setMsg(t('login.resent', {email: pendingEmail}))
      setCooldown(60)
    } catch (e: any) { setErr(e.message || 'Błąd') }
  }

  const title = mode === 'login' ? t('login.title.login') : mode === 'register' ? t('login.title.register') : t('login.title.verify')
  return (
    <div className="login-wrap">
      <div className="card">
        <div className="row" style={{justifyContent:'space-between', alignItems:'flex-start', gap:8}}>
          <div>
            <h2 style={{marginBottom:0}}>{title}</h2>
            <p className="muted">{t('login.subtitle')}</p>
          </div>
          <select aria-label="Language" value={locale} onChange={e=>setLocale(e.target.value as 'en'|'pl')} style={{width:'auto'}}>
            <option value="en">EN</option>
            <option value="pl">PL</option>
          </select>
        </div>
        {err && <div className="error">{err}</div>}
        {msg && <div className="success">{msg}</div>}
        {devCode && (
          <div className="small" style={{border:'1px dashed var(--border)', padding:8, borderRadius:8, marginBottom:8}}>
            {t('login.dev_code')} <strong>{devCode}</strong>
          </div>
        )}
        <form onSubmit={submit}>
          {mode === 'login' && (
            <>
              <label>{t('login.login_or_email')}</label>
              <input value={login} onChange={e=>setLogin(e.target.value)} autoComplete="username" />
              <label>{t('login.password')}</label>
              <input type="password" value={password} onChange={e=>setPassword(e.target.value)} autoComplete="current-password" />
            </>
          )}
          {mode === 'register' && (
            <>
              <label>{t('login.email')}</label>
              <input type="email" value={email} onChange={e=>setEmail(e.target.value)} autoComplete="email" />
              <label>{t('login.username')}</label>
              <input value={username} onChange={e=>setUsername(e.target.value)} autoComplete="username" />
              <label>{t('login.display_name')}</label>
              <input value={displayName} onChange={e=>setDisplayName(e.target.value)} />
              <label>{t('login.password_min')}</label>
              <input type="password" value={password} onChange={e=>setPassword(e.target.value)} autoComplete="new-password" />
            </>
          )}
          {mode === 'verify' && (
            <>
              <p className="small muted">{t('login.code_sent')} <strong>{pendingEmail}</strong>. {t('login.code_prompt')}</p>
              <label>{t('login.code_label')}</label>
              <input
                value={code}
                onChange={e=>setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                inputMode="numeric"
                placeholder="000000"
                autoComplete="one-time-code"
              />
              <div className="row" style={{marginTop:8}}>
                <button type="button" onClick={resend} disabled={cooldown > 0}>
                  {cooldown > 0 ? t('login.resend_in', {s: cooldown}) : t('login.resend')}
                </button>
              </div>
            </>
          )}
          <div className="row" style={{marginTop:12}}>
            {mode === 'verify' ? (
              <button className="primary" type="submit" disabled={code.length !== 6}>{t('login.confirm_code')}</button>
            ) : (
              <button className="primary" type="submit">{mode === 'login' ? t('login.sign_in') : t('login.send_code')}</button>
            )}
            <button type="button" onClick={()=>switchMode(mode==='login'?'register':'login')}>
              {mode === 'login' ? t('login.create_account') : t('login.have_account')}
            </button>
          </div>
        </form>
        <p className="small muted" style={{marginTop:12}}>{t('login.footer')}</p>
      </div>
    </div>
  )
}

function AdminUsersPage({ currentUser }: { currentUser: User }) {
  const { t } = useI18n()
  const [users, setUsers] = useState<User[]>([])
  const [filter, setFilter] = useState('')
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')

  async function load() {
    try { setUsers(await api.adminListUsers(filter || undefined)) } catch(e:any){ setErr(e.message) }
  }
  useEffect(() => { load() }, [filter])

  async function change(u: User, status: string) {
    if (status === 'blocked' && !confirm(t('admin.confirm_block', {email: u.email}))) return
    setBusy(u.id); setErr(''); setMsg('')
    try {
      await api.adminSetStatus(u.id, status)
      setMsg(t('admin.msg_status', {email: u.email}))
      await load()
    } catch(e:any){ setErr(e.message) } finally { setBusy('') }
  }

  async function remove(u: User) {
    if (!confirm(t('admin.confirm_delete', {email: u.email}))) return
    setBusy(u.id); setErr(''); setMsg('')
    try {
      await api.adminDeleteUser(u.id)
      setMsg(t('admin.msg_deleted', {email: u.email}))
      await load()
    } catch(e:any){ setErr(e.message) } finally { setBusy('') }
  }

  async function changeRole(u: User, role: 'admin' | 'user') {
    if (role === 'user' && !confirm(t('admin.confirm_demote', {email: u.email}))) return
    setBusy(u.id); setErr(''); setMsg('')
    try {
      await api.adminSetRole(u.id, role)
      setMsg(t('admin.msg_role', {email: u.email, role: role === 'admin' ? t('admin.role_admin') : t('admin.role_user')}))
      await load()
    } catch(e:any){ setErr(e.message) } finally { setBusy('') }
  }

  const labels: Record<string,string> = { pending: t('admin.status.pending'), active: t('admin.status.active'), blocked: t('admin.status.blocked') }
  const activeAdmins = users.filter(u => u.role === 'admin' && u.status === 'active').length

  return (
    <div className="grid">
      <div className="card">
        <div className="row" style={{justifyContent:'space-between', flexWrap:'wrap', gap:8}}>
          <h2 style={{margin:0}}>{t('admin.title')}</h2>
          <select value={filter} onChange={e=>setFilter(e.target.value)}>
            <option value="">{t('admin.all')}</option>
            <option value="pending">{t('admin.pending')}</option>
            <option value="active">{t('admin.active')}</option>
            <option value="blocked">{t('admin.blocked')}</option>
          </select>
        </div>
        <p className="small muted">{t('admin.note')}</p>
        {!filter && activeAdmins < 2 && (
          <div className="error">{t('admin.warn_admins', {n: activeAdmins})}</div>
        )}
        {err && <div className="error">{err}</div>}
        {msg && <div className="success">{msg}</div>}
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th>{t('admin.email')}</th><th>{t('admin.login')}</th><th>{t('admin.name')}</th><th>{t('admin.role')}</th><th>{t('admin.status')}</th><th></th></tr>
            </thead>
            <tbody>
              {users.map(u => {
                const self = u.id === currentUser.id
                const guarded = u.role === 'admin' && u.status === 'active' && activeAdmins <= 2
                const guardTitle = guarded ? t('admin.guard') : undefined
                return (
                  <tr key={u.id}>
                    <td>{u.email}{self ? ` ${t('admin.you')}` : ''}</td>
                    <td>{u.username}</td>
                    <td>{u.display_name}</td>
                    <td>{u.role === 'admin' ? t('admin.role_admin') : t('admin.role_user')}</td>
                    <td><span className={'badge ' + (u.status === 'active' ? 'ok' : u.status === 'blocked' ? 'err' : '')}>{labels[u.status] || u.status}</span></td>
                    <td>
                      {self ? null : (
                        <div className="row" style={{flexWrap:'wrap', gap:6}}>
                          {u.role === 'admin' ? (
                            <button disabled={busy === u.id || guarded} title={guardTitle} onClick={()=>changeRole(u, 'user')}>{t('admin.remove_admin')}</button>
                          ) : (
                            <button disabled={busy === u.id} onClick={()=>changeRole(u, 'admin')}>{t('admin.make_admin')}</button>
                          )}
                          {u.status !== 'active' && <button disabled={busy === u.id} onClick={()=>change(u, 'active')}>{t('admin.activate')}</button>}
                          {u.status !== 'blocked' && <button disabled={busy === u.id || guarded} title={guardTitle} onClick={()=>change(u, 'blocked')}>{t('admin.block')}</button>}
                          <button disabled={busy === u.id || guarded} title={guardTitle} onClick={()=>remove(u)}>{t('admin.delete')}</button>
                        </div>
                      )}
                    </td>
                  </tr>
                )
              })}
              {users.length === 0 && <tr><td colSpan={6} className="muted">{t('admin.none')}</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

function parseSecrets(text: string, t?: (k:string)=>string): Record<string,string> | null {
  const trimmed = text.trim()
  if (!trimmed) return null
  let parsed: any
  try { parsed = JSON.parse(trimmed) } catch {
    throw new Error(t ? t('err.secrets_json') : 'Secrets must be valid JSON, e.g. {"login":"...","password":"..."}.')
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error(t ? t('err.secrets_object') : 'Secrets must be a JSON object.')
  }
  const out: Record<string,string> = {}
  for (const [k, v] of Object.entries(parsed)) {
    const key = String(k).trim()
    if (key) out[key] = String(v)
  }
  return Object.keys(out).length ? out : null
}

function ProfilePage({ user, onSaved, onLogout }: { user: User; onSaved: () => Promise<any>; onLogout: () => void }) {
  const { t } = useI18n()
  const [username, setUsername] = useState(user.username)
  const [displayName, setDisplayName] = useState(user.display_name)
  const [currentPwd, setCurrentPwd] = useState('')
  const [newPwd, setNewPwd] = useState('')
  const [confirmPwd, setConfirmPwd] = useState('')
  const [newEmail, setNewEmail] = useState('')
  const [emailPwd, setEmailPwd] = useState('')
  const [emailCode, setEmailCode] = useState('')
  const [emailSent, setEmailSent] = useState(false)
  const [devCode, setDevCode] = useState('')
  const [cooldown, setCooldown] = useState(0)
  const [deletePwd, setDeletePwd] = useState('')
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState('')
  const nav = useNavigate()

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = setTimeout(() => setCooldown(c => Math.max(0, c - 1)), 1000)
    return () => clearTimeout(timer)
  }, [cooldown])

  function done() {
    onLogout()
    nav('/login')
  }

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault(); setBusy('profile'); setErr(''); setMsg('')
    try {
      await api.updateProfile({ username, display_name: displayName })
      await onSaved()
      setMsg(t('profile.saved'))
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  async function changePwd(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg('')
    if (newPwd !== confirmPwd) { setErr(t('profile.pwd_mismatch')); return }
    setBusy('password')
    try {
      await api.changePassword(currentPwd, newPwd)
      alert(t('profile.pwd_changed'))
      done()
    } catch (e: any) { setErr(e.message); setBusy('') }
  }

  async function sendEmailCode(e: React.FormEvent) {
    e.preventDefault(); setBusy('email'); setErr(''); setMsg('')
    try {
      const r = await api.requestEmailChange(newEmail, emailPwd)
      setEmailSent(true)
      setEmailCode('')
      setDevCode(r.dev_code || '')
      setMsg(t('profile.email_sent_to', {email: newEmail}))
      setCooldown(60)
    } catch (e: any) { setErr(e.message) } finally { setBusy('') }
  }

  async function resendEmailCode() {
    setErr(''); setMsg('')
    try {
      const r = await api.resendEmailChange(newEmail)
      setDevCode(r.dev_code || '')
      setMsg(t('profile.email_resent', {email: newEmail}))
      setCooldown(60)
    } catch (e: any) { setErr(e.message) }
  }

  async function verifyEmail(e: React.FormEvent) {
    e.preventDefault(); setBusy('email'); setErr(''); setMsg('')
    try {
      await api.verifyEmailChange(newEmail, emailCode)
      alert(t('profile.email_changed'))
      done()
    } catch (e: any) { setErr(e.message); setBusy('') }
  }

  async function deleteAccount(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg('')
    if (!confirm(t('profile.delete_confirm'))) return
    setBusy('delete')
    try {
      await api.deleteAccount(deletePwd)
      alert(t('profile.deleted'))
      done()
    } catch (e: any) { setErr(e.message); setBusy('') }
  }

  return (
    <div className="grid">
      {err && <div className="error">{err}</div>}
      {msg && <div className="success">{msg}</div>}

      <div className="card">
        <h2>{t('profile.title')}</h2>
        <p className="small muted">{t('profile.email_status')} <strong>{user.email}</strong> · {t('profile.status')} <span className="badge">{user.status}</span> · {t('profile.role')} {user.role}</p>
        <form onSubmit={saveProfile}>
          <label>{t('profile.username')}</label>
          <input value={username} onChange={e=>setUsername(e.target.value)} />
          <label>{t('profile.display_name')}</label>
          <input value={displayName} onChange={e=>setDisplayName(e.target.value)} />
          <div className="row" style={{marginTop:12}}>
            <button className="primary" type="submit" disabled={busy==='profile'}>{t('profile.save')}</button>
          </div>
        </form>
      </div>

      <div className="card">
        <h2>{t('profile.pwd_title')}</h2>
        <form onSubmit={changePwd}>
          <label>{t('profile.pwd_current')}</label>
          <input type="password" value={currentPwd} onChange={e=>setCurrentPwd(e.target.value)} autoComplete="current-password" />
          <label>{t('profile.pwd_new')}</label>
          <input type="password" value={newPwd} onChange={e=>setNewPwd(e.target.value)} autoComplete="new-password" />
          <label>{t('profile.pwd_repeat')}</label>
          <input type="password" value={confirmPwd} onChange={e=>setConfirmPwd(e.target.value)} autoComplete="new-password" />
          <div className="row" style={{marginTop:12}}>
            <button className="primary" type="submit" disabled={busy==='password'}>{t('profile.pwd_change')}</button>
          </div>
        </form>
        <p className="small muted">{t('profile.pwd_note')}</p>
      </div>

      <div className="card">
        <h2>{t('profile.email_title')}</h2>
        <p className="small muted">{t('profile.email_note')}</p>
        {!emailSent ? (
          <form onSubmit={sendEmailCode}>
            <label>{t('profile.email_new')}</label>
            <input type="email" value={newEmail} onChange={e=>setNewEmail(e.target.value)} />
            <label>{t('profile.email_current_pwd')}</label>
            <input type="password" value={emailPwd} onChange={e=>setEmailPwd(e.target.value)} autoComplete="current-password" />
            <div className="row" style={{marginTop:12}}>
              <button className="primary" type="submit" disabled={busy==='email'}>{t('profile.email_send')}</button>
            </div>
          </form>
        ) : (
          <form onSubmit={verifyEmail}>
            <p className="small">{t('profile.email_code_prompt', {email: newEmail})}</p>
            {devCode && (
              <div className="small" style={{border:'1px dashed var(--border)', padding:8, borderRadius:8, marginBottom:8}}>
                {t('profile.email_dev_code')} <strong>{devCode}</strong>
              </div>
            )}
            <label>{t('profile.email_code')}</label>
            <input value={emailCode} onChange={e=>setEmailCode(e.target.value.replace(/\D/g,'').slice(0,6))} inputMode="numeric" placeholder="000000" autoComplete="one-time-code" />
            <div className="row" style={{marginTop:12}}>
              <button className="primary" type="submit" disabled={busy==='email' || emailCode.length!==6}>{t('profile.email_confirm')}</button>
              <button type="button" onClick={resendEmailCode} disabled={cooldown>0}>{cooldown>0 ? t('profile.email_resend_in', {s: cooldown}) : t('profile.email_resend')}</button>
              <button type="button" onClick={()=>{setEmailSent(false); setDevCode(''); setEmailCode(''); setMsg('')}}>{t('profile.cancel')}</button>
            </div>
          </form>
        )}
      </div>

      <div className="card">
        <h2>{t('profile.delete_title')}</h2>
        <p className="small muted">{t('profile.delete_note')}</p>
        <form onSubmit={deleteAccount}>
          <label>{t('profile.delete_confirm_pwd')}</label>
          <input type="password" value={deletePwd} onChange={e=>setDeletePwd(e.target.value)} autoComplete="current-password" />
          <div className="row" style={{marginTop:12}}>
            <button className="danger" type="submit" disabled={busy==='delete'}>{t('profile.delete_btn')}</button>
          </div>
        </form>
      </div>
    </div>
  )
}

const emptyTask = {
  title: '', description: '', task_type: 'one_time', status: 'active', action_type: 'report',
  action_params: { prompt: '' }, notify_channels: { email: '' }, connection_refs: {},
  schedule: { kind: 'once', timezone: 'Europe/Warsaw', interval_n: 1, run_at_time: '09:00', run_at_datetime: '', enabled: true, days_of_week: [], days_of_month: [], months: [] }
}

function fmtNextRun(task: Task, locale: string, t: (k:string)=>string) {
  const dt = task.schedule?.next_run_at
  if (!dt) return t('dash.no_date')
  const d = new Date(dt)
  if (Number.isNaN(d.getTime())) return dt
  return d.toLocaleString(locale === 'pl' ? 'pl-PL' : 'en-GB')
}

function Dashboard() {
  const { t, locale } = useI18n()
  const [tasks, setTasks] = useState<Task[]>([])
  const [err, setErr] = useState('')
  const nav = useNavigate()

  async function load() { try { setTasks(await api.listTasks()) } catch(e:any){ setErr(e.message) } }
  useEffect(()=>{ load() }, [])

  return (
    <div className="grid">
      <div className="card" style={{padding: 0, overflow: 'hidden'}}>
        <div style={{padding:'16px', borderBottom:'1px solid var(--border)', display:'flex', justifyContent:'space-between', gap:12, alignItems:'center', flexWrap:'wrap'}}>
          <div>
            <div className="small muted" style={{marginBottom:4}}>{t('dash.panel')}</div>
            <h2 style={{margin:0}}>{t('dash.title')}</h2>
          </div>
          <button className="primary" onClick={()=>nav('/tasks/new')}>{t('dash.new')}</button>
        </div>
        <div style={{padding:'16px'}}>
          {err && <div className="error">{err}</div>}
          <p className="muted small" style={{marginTop:0}}>{t('dash.sorted')}</p>
          <ul className="list">
            {tasks.map(task => (
              <li key={task.id}>
                <div className="row" style={{justifyContent:'space-between', alignItems:'flex-start'}}>
                  <div style={{flex:1, minWidth:220}}>
                    <div className="task-title">{task.title}</div>
                    <div className="small muted" style={{marginTop:4}}>
                      {t('dash.next_run')} <strong>{fmtNextRun(task, locale, t)}</strong>
                    </div>
                    {task.description ? <div className="small" style={{marginTop:6}}>{task.description}</div> : null}
                    <div className="small muted" style={{marginTop:6}}>
                      {task.task_type === 'recurring' ? t('dash.recurring') : t('dash.one_time')} / {task.action_type} / <span className="badge">{task.status}</span>
                    </div>
                  </div>
                  <div className="row">
                    <button onClick={()=>nav(`/tasks/${task.id}`)}>{t('dash.open_edit')}</button>
                  </div>
                </div>
              </li>
            ))}
            {tasks.length===0 && <li className="muted">{t('dash.empty')}</li>}
          </ul>
        </div>
      </div>
    </div>
  )
}

function NewTaskPage({ user }: { user: User }) {
  const { t } = useI18n()
  const [form, setForm] = useState<any>({...emptyTask, notify_channels:{email: user.email}})
  const [secretsText, setSecretsText] = useState('')
  const [notifyEmail, setNotifyEmail] = useState(true)
  const [notifySignal, setNotifySignal] = useState(false)
  const [assess, setAssess] = useState<any>(null)
  const [assessBusy, setAssessBusy] = useState(false)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const nav = useNavigate()

  async function assessTask() {
    if (!form.title.trim()) { setErr(t('task.assess_need_title')); return }
    setAssessBusy(true); setErr(''); setAssess(null)
    try {
      const schedule = form.task_type === 'recurring'
        ? { ...form.schedule, interval_n: Number(form.schedule.interval_n || 1) }
        : null
      const r = await api.assessTask({
        title: form.title,
        description: form.description,
        action_type: form.action_type,
        action_params: { prompt: form.action_params?.prompt || '' },
        schedule,
      })
      setAssess(r)
    } catch (e:any) { setErr(e.message) } finally { setAssessBusy(false) }
  }

  async function create(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr('')
    try {
      const notify: any = {}
      if (notifyEmail) notify.email = (form.notify_channels?.email || user.email).trim()
      else notify.email = false
      if (notifySignal) notify.signal = true
      const payload: any = {
        title: form.title, description: form.description, task_type: form.task_type, status: form.status,
        action_type: form.action_type, action_params: { prompt: form.action_params?.prompt || '' },
        notify_channels: notify,
        connection_refs: {}
      }
      const secrets = parseSecrets(secretsText, t)
      if (secrets) payload.secrets = secrets
      if (form.task_type === 'recurring' || form.schedule?.kind === 'once' && form.schedule?.run_at_datetime) {
        payload.schedule = { ...form.schedule, interval_n: Number(form.schedule.interval_n||1) }
        if (!payload.schedule.run_at_datetime) delete payload.schedule.run_at_datetime
        if (!payload.schedule.run_at_time) delete payload.schedule.run_at_time
      } else {
        payload.schedule = null
      }
      const created = await api.createTask(payload)
      nav(`/tasks/${created.id}`)
    } catch(e:any){ setErr(e.message) } finally { setBusy(false) }
  }

  return (
    <div className="grid">
      <div className="card">
        <div className="row" style={{justifyContent:'space-between', marginBottom:8}}>
          <h2 style={{margin:0}}>{t('task.new_title')}</h2>
          <button onClick={()=>nav('/')}>{t('task.back_list')}</button>
        </div>
        {err && <div className="error">{err}</div>}
        <form onSubmit={create}>
          <label>{t('task.title')}</label>
          <input value={form.title} onChange={e=>setForm({...form, title:e.target.value})} required />
          <label>{t('task.desc')}</label>
          <textarea value={form.description} onChange={e=>setForm({...form, description:e.target.value})} />
          <div className="row">
            <div style={{flex:1}}><label>{t('task.type')}</label>
              <select value={form.task_type} onChange={e=>setForm({...form, task_type:e.target.value})}>
                <option value="one_time">{t('dash.one_time')}</option>
                <option value="recurring">{t('dash.recurring')}</option>
              </select>
            </div>
            <div style={{flex:1}}><label>{t('task.status')}</label>
              <select value={form.status} onChange={e=>setForm({...form, status:e.target.value})}>
                <option value="active">{t('task.status.active')}</option><option value="draft">{t('task.status.draft')}</option><option value="paused">{t('task.status.paused')}</option>
              </select>
            </div>
          </div>
          <label>{t('task.action')}</label>
          <select value={form.action_type} onChange={e=>setForm({...form, action_type:e.target.value})}>
            <option value="report">{t('task.action.report')}</option>
            <option value="web_search">{t('task.action.web_search')}</option>
            <option value="summary">{t('task.action.summary')}</option>
          </select>
          <label>{t('task.prompt_extra')}</label>
          <textarea value={form.action_params.prompt} onChange={e=>setForm({...form, action_params:{...form.action_params, prompt:e.target.value}})} />
          <h3>{t('task.notify_title')}</h3>
          <label style={{display:'flex', gap:8, alignItems:'center'}}>
            <input type="checkbox" checked={notifyEmail} onChange={e=>setNotifyEmail(e.target.checked)} style={{width:'auto'}} />
            {t('task.notify_email')}
          </label>
          {notifyEmail && (
            <input value={form.notify_channels.email||''} onChange={e=>setForm({...form, notify_channels:{...form.notify_channels, email:e.target.value}})} placeholder={user.email} />
          )}
          <label style={{display:'flex', gap:8, alignItems:'center'}}>
            <input
              type="checkbox"
              checked={notifySignal}
              onChange={e=>setNotifySignal(e.target.checked)}
              disabled={!user.signal_account}
              style={{width:'auto'}}
            />
            {t('task.notify_signal')}
          </label>
          {!user.signal_account && <p className="small muted">{t('task.notify_signal_hint')}</p>}
          <label>{t('task.secrets')}</label>
          <textarea value={secretsText} onChange={e=>setSecretsText(e.target.value)} placeholder='{"login":"...","password":"..."}' />
          <p className="small muted">{t('task.secrets_hint')}</p>
          <h3>{t('task.schedule')}</h3>
          <div className="row">
            <div style={{flex:1}}><label>{t('task.schedule_kind')}</label>
              <select value={form.schedule.kind} onChange={e=>setForm({...form, schedule:{...form.schedule, kind:e.target.value}})}>
                <option value="once">{t('task.kind.once')}</option><option value="minutely">{t('task.kind.minutely')}</option><option value="hourly">{t('task.kind.hourly')}</option>
                <option value="daily">{t('task.kind.daily')}</option><option value="weekly">{t('task.kind.weekly')}</option><option value="monthly">{t('task.kind.monthly')}</option><option value="yearly">{t('task.kind.yearly')}</option>
              </select>
            </div>
            <div style={{flex:1}}><label>{t('task.interval')}</label><input type="number" min={1} value={form.schedule.interval_n} onChange={e=>setForm({...form, schedule:{...form.schedule, interval_n:e.target.value}})} /></div>
          </div>
          <div className="row">
            <div style={{flex:1}}><label>{t('task.time_hhmm')}</label><input value={form.schedule.run_at_time||''} onChange={e=>setForm({...form, schedule:{...form.schedule, run_at_time:e.target.value}})} placeholder="09:00" /></div>
            <div style={{flex:1}}><label>{t('task.once_datetime')}</label><input value={form.schedule.run_at_datetime||''} onChange={e=>setForm({...form, schedule:{...form.schedule, run_at_datetime:e.target.value}})} placeholder="2026-12-12T09:00:00+01:00" /></div>
          </div>
          <div className="row" style={{marginTop:12, flexWrap:'wrap'}}>
            <button className="primary" disabled={busy} type="submit">{t('task.create')}</button>
            <button type="button" onClick={assessTask} disabled={assessBusy}>{assessBusy ? t('task.assessing') : t('task.assess')}</button>
            <button type="button" onClick={()=>nav('/')}>{t('task.cancel')}</button>
          </div>
          {assess && (
            <div className="card" style={{marginTop:12, padding:12, border:'1px solid var(--border)'}}>
              {!assess.ok && <div className="error">{t('task.assess_failed')} {assess.error || t('task.assess_ai_error')}</div>}
              {assess.ok && (
                <>
                  <div className="row" style={{gap:8, flexWrap:'wrap'}}>
                    <span className={'badge ' + (assess.risk === 'low' ? 'ok' : assess.risk === 'high' || assess.feasible === false ? 'err' : '')}>
                      {t('task.risk')} {assess.risk === 'low' ? t('task.risk.low') : assess.risk === 'medium' ? t('task.risk.medium') : assess.risk === 'high' ? t('task.risk.high') : t('task.risk.unknown')}
                    </span>
                    <span className={'badge ' + (assess.feasible ? 'ok' : assess.feasible === false ? 'err' : '')}>
                      {assess.feasible ? t('task.feasible') : assess.feasible === false ? t('task.not_feasible') : t('task.feasible_unknown')}
                    </span>
                  </div>
                  {assess.summary && <p className="small" style={{marginTop:8}}>{assess.summary}</p>}
                  {assess.notes && assess.notes.length > 0 && (
                    <ul className="small" style={{margin:'8px 0 0 18px'}}>
                      {assess.notes.map((n: string, i: number) => <li key={i}>{n}</li>)}
                    </ul>
                  )}
                  <p className="small muted">{t('task.assess_note')}</p>
                </>
              )}
            </div>
          )}
        </form>
      </div>
    </div>
  )
}

function TaskDetail() {
  const { t, locale } = useI18n()
  const id = window.location.pathname.split('/').pop()!
  const [task, setTask] = useState<Task | null>(null)
  const [runs, setRuns] = useState<TaskRun[]>([])
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [saving, setSaving] = useState(false)
  const [secretsText, setSecretsText] = useState('')

  async function load() {
    try {
      const tasks = await api.listTasks()
      const t = tasks.find(x => x.id === id) || null
      setTask(t)
      setRuns(await api.listRuns(id))
    } catch (e:any) { setErr(e.message) }
  }
  useEffect(()=>{ load() }, [id])

  async function save() {
    if (!task) return
    setSaving(true); setErr(''); setMsg('')
    try {
      const payload: any = {
        title: task.title, description: task.description, task_type: task.task_type, status: task.status,
        action_type: task.action_type, action_params: task.action_params_json || {}, notify_channels: task.notify_channels_json || {}, connection_refs: task.connection_refs_json || {},
      }
      const secrets = parseSecrets(secretsText, t)
      if (secrets) payload.secrets = secrets
      if (task.schedule) payload.schedule = {
        timezone: task.schedule.timezone || 'Europe/Warsaw', kind: task.schedule.kind, interval_n: Number(task.schedule.interval_n||1),
        days_of_week: task.schedule.days_of_week||[], days_of_month: task.schedule.days_of_month||[], months: task.schedule.months||[],
        run_at_time: task.schedule.run_at_time || null, run_at_datetime: task.schedule.run_at_datetime || null, enabled: task.schedule.enabled !== false
      }
      const updated = await api.updateTask(task.id, payload)
      setTask(updated); setSecretsText(''); setMsg(t('task.saved'))
    } catch(e:any){ setErr(e.message) } finally { setSaving(false) }
  }

  async function clearSecrets() {
    if (!task || !confirm(t('task.secrets_delete_confirm'))) return
    setSaving(true); setErr(''); setMsg('')
    try {
      const updated = await api.updateTask(task.id, { secrets: {} })
      setTask(updated); setSecretsText(''); setMsg(t('task.secrets_deleted'))
    } catch(e:any){ setErr(e.message) } finally { setSaving(false) }
  }

  async function runNow() {
    if (!task) return
    setErr(''); setMsg('')
    try { await api.runTask(task.id); setMsg(t('task.queued')); await load() } catch(e:any){ setErr(e.message) }
  }

  async function remove() {
    if (!task || !confirm(t('task.delete_confirm'))) return
    try { await api.deleteTask(task.id); window.location.href='/' } catch(e:any){ setErr(e.message) }
  }

  if (!task) return <div className="card"><p>{t('common.loading_task')}</p>{err && <div className="error">{err}</div>}</div>
  const notify = task.notify_channels_json || {}
  const emailOn = notify.email !== false
  const signalOn = !!notify.signal
  function setNotify(patch: any) {
    setTask({ ...task!, notify_channels_json: { ...notify, ...patch } })
  }

  return (
    <div className="grid two">
      <div className="card">
        <h2>{t('task.edit_title')}</h2>
        {err && <div className="error">{err}</div>}
        {msg && <div className="success">{msg}</div>}
        <label>{t('task.title')}</label><input value={task.title} onChange={e=>setTask({...task, title:e.target.value})} />
        <label>{t('task.desc')}</label><textarea value={task.description||''} onChange={e=>setTask({...task, description:e.target.value})} />
        <div className="row">
          <div style={{flex:1}}><label>{t('task.status')}</label>
            <select value={task.status} onChange={e=>setTask({...task, status:e.target.value})}>
              <option value="active">{t('task.status.active')}</option><option value="draft">{t('task.status.draft')}</option><option value="paused">{t('task.status.paused')}</option><option value="done">{t('task.status.done')}</option>
            </select>
          </div>
          <div style={{flex:1}}><label>{t('task.type')}</label>
            <select value={task.task_type} onChange={e=>setTask({...task, task_type:e.target.value})}>
              <option value="one_time">{t('dash.one_time')}</option><option value="recurring">{t('dash.recurring')}</option>
            </select>
          </div>
        </div>
        <label>{t('task.action')}</label>
        <select value={task.action_type} onChange={e=>setTask({...task, action_type:e.target.value})}>
          <option value="report">{t('task.action.report')}</option><option value="web_search">{t('task.action.web_search')}</option><option value="summary">{t('task.action.summary')}</option>
        </select>
        <label>{t('task.prompt_label')}</label>
        <textarea value={task.action_params_json?.prompt||''} onChange={e=>setTask({...task, action_params_json:{...(task.action_params_json||{}), prompt:e.target.value}})} />
        <h3>{t('task.notify_title')}</h3>
        <label style={{display:'flex', gap:8, alignItems:'center'}}>
          <input type="checkbox" checked={emailOn} onChange={e=>setNotify({email: e.target.checked ? (notify.email || '') : false})} style={{width:'auto'}} />
          {t('task.notify_email')}
        </label>
        {emailOn && <input value={typeof notify.email === 'string' ? notify.email : ''} onChange={e=>setNotify({email:e.target.value})} placeholder={t('task.notify_email')} />}
        <label style={{display:'flex', gap:8, alignItems:'center'}}>
          <input type="checkbox" checked={signalOn} onChange={e=>setNotify({signal: e.target.checked})} style={{width:'auto'}} />
          {t('task.notify_signal')}
        </label>
        <label>{t('task.secrets')}</label>
        {task.secret_keys && task.secret_keys.length > 0 && (
          <p className="small muted">{t('task.secrets_saved')} <strong>{task.secret_keys.join(', ')}</strong></p>
        )}
        <textarea value={secretsText} onChange={e=>setSecretsText(e.target.value)} placeholder={t('task.secrets_placeholder_edit')} />
        <div className="row">
          <button type="button" onClick={clearSecrets} disabled={saving || !(task.secret_keys && task.secret_keys.length)}>{t('task.secrets_delete')}</button>
        </div>
        <p className="small muted">{t('task.secrets_never_returned')}</p>
        <h3>{t('task.schedule')}</h3>
        <div className="row">
          <div style={{flex:1}}><label>{t('task.schedule_kind')}</label>
            <select value={task.schedule?.kind||'once'} onChange={e=>setTask({...task, schedule:{...(task.schedule||{timezone:'Europe/Warsaw',interval_n:1,enabled:true}), kind:e.target.value}})}>
              <option value="once">{t('task.kind.once')}</option><option value="minutely">{t('task.kind.minutely')}</option><option value="hourly">{t('task.kind.hourly')}</option>
              <option value="daily">{t('task.kind.daily')}</option><option value="weekly">{t('task.kind.weekly')}</option><option value="monthly">{t('task.kind.monthly')}</option><option value="yearly">{t('task.kind.yearly')}</option>
            </select>
          </div>
          <div style={{flex:1}}><label>{t('task.interval_short')}</label><input type="number" min={1} value={task.schedule?.interval_n||1} onChange={e=>setTask({...task, schedule:{...(task.schedule||{}), interval_n:Number(e.target.value)}})} /></div>
        </div>
        <div className="row">
          <div style={{flex:1}}><label>{t('task.time_hhmm')}</label><input value={task.schedule?.run_at_time||''} onChange={e=>setTask({...task, schedule:{...(task.schedule||{}), run_at_time:e.target.value}})} /></div>
          <div style={{flex:1}}><label>{t('task.once_datetime_short')}</label><input value={task.schedule?.run_at_datetime||''} onChange={e=>setTask({...task, schedule:{...(task.schedule||{}), run_at_datetime:e.target.value}})} /></div>
        </div>
        <div className="row" style={{marginTop:12}}>
          <button className="primary" onClick={save} disabled={saving}>{t('task.save')}</button>
          <button onClick={runNow}>{t('task.run_now')}</button>
          <button className="danger" onClick={remove}>{t('task.delete')}</button>
        </div>
        <p className="small muted">{t('dash.next_run')} <strong>{task.schedule?.next_run_at || t('dash.no_date')}</strong></p>
      </div>

      <div className="card">
        <h2>{t('runs.title')}</h2>
        <ul className="list">
          {runs.map(r => (
            <li key={r.id}>
              <div className="row" style={{justifyContent:'space-between'}}>
                <div><span className="badge">{r.status}</span> <span className="small muted">{r.trigger}</span></div>
                <div className="small muted">{r.created_at ? new Date(r.created_at).toLocaleString(locale === 'pl' ? 'pl-PL' : 'en-GB') : ''}</div>
              </div>
              {r.result_summary && <div style={{marginTop:8}}><strong>{t('runs.summary')}</strong><div className="small">{r.result_summary}</div></div>}
              {r.error_text && <div className="error small" style={{marginTop:8}}>{r.error_text}</div>}
              {r.notify_status_json && Object.keys(r.notify_status_json).length > 0 && (
                <div className="small muted" style={{marginTop:6}}>
                  {t('runs.notifications')} {Object.entries(r.notify_status_json).map(([ch, v]: any) => `${ch}: ${v?.sent ? t('runs.sent') : (v?.reason || t('runs.skipped'))}`).join(' · ')}
                </div>
              )}
              {r.result_full && <details style={{marginTop:8}}><summary>{t('runs.full')}</summary><pre className="result">{r.result_full}</pre></details>}
            </li>
          ))}
          {runs.length===0 && <li className="muted">{t('runs.empty')}</li>}
        </ul>
      </div>
    </div>
  )
}

function ChatPage({ user }: { user: User }) {
  const { t } = useI18n()
  const [messages, setMessages] = useState<{role:string;content:string}[]>([
    {role:'assistant', content: t('chat.hello')}
  ])
  const [input, setInput] = useState('')
  const [mode, setMode] = useState<'chat'|'task_draft'>('chat')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  async function send(e: React.FormEvent) {
    e.preventDefault()
    const text = input.trim(); if (!text) return
    setInput(''); setErr(''); setMessages(m=>[...m,{role:'user',content:text}]); setBusy(true)
    try {
      const r = await api.chat(text, mode)
      if (!r.ok) throw new Error(r.error || t('chat.error'))
      setMessages(m=>[...m,{role:'assistant',content:r.reply}])
    } catch(e:any) {
      setErr(e.message); setMessages(m=>[...m,{role:'assistant',content:t('chat.error')}])
    } finally { setBusy(false) }
  }

  return (
    <div className="grid">
      <div className="card">
        <h2>{t('chat.title')}</h2>
        <p className="muted small">{t('chat.mode')} {mode === 'chat' ? t('chat.mode.chat') : t('chat.mode.task')}.</p>
        {err && <div className="error">{err}</div>}
        <div className="row" style={{marginBottom:8}}>
          <button className={mode==='chat'?'primary':''} onClick={()=>setMode('chat')}>{t('chat.btn.chat')}</button>
          <button className={mode==='task_draft'?'primary':''} onClick={()=>setMode('task_draft')}>{t('chat.btn.task')}</button>
        </div>
        <div className="chat-box">
          {messages.map((m,i)=>(<div className="msg" key={i}><div className="role">{m.role==='user' ? user.display_name : t('app.name') + ' AI'}</div><div>{m.content}</div></div>))}
        </div>
        <form onSubmit={send} style={{marginTop:12}}>
          <label>{t('chat.message')}</label>
          <textarea value={input} onChange={e=>setInput(e.target.value)} placeholder={mode==='task_draft' ? t('chat.placeholder.task') : t('chat.placeholder.chat')} />
          <div className="row" style={{marginTop:8}}>
            <button className="primary" disabled={busy} type="submit">{t('chat.send')}</button>
          </div>
        </form>
      </div>
    </div>
  )
}

function SettingsPage({ user, onSaved }: { user: User; onSaved: () => Promise<any> }) {
  const { t, locale, setLocale } = useI18n()
  const [theme, setTheme] = useState(user.theme || 'system')
  const [bg, setBg] = useState(user.background_pref || 'default')
  const [timezone, setTimezone] = useState(user.timezone || 'Europe/Warsaw')
  const [lang, setLang] = useState<'en'|'pl'>((user.locale as any) === 'pl' ? 'pl' : 'en')
  const [signalAccount, setSignalAccount] = useState(user.signal_account || '')
  const [llmProvider, setLlmProvider] = useState(user.llm_provider || 'opencode')
  const [llmModel, setLlmModel] = useState(user.llm_model || '')
  const [llmModels, setLlmModels] = useState<string[]>([])
  const [llmModelsErr, setLlmModelsErr] = useState('')
  const [llmLoading, setLlmLoading] = useState(false)
  const [msg, setMsg] = useState('')
  const [signalMsg, setSignalMsg] = useState('')
  const [signalLink, setSignalLink] = useState<any>(null)
  const [signalBusy, setSignalBusy] = useState(false)
  const [err, setErr] = useState('')

  async function loadModels(provider: string) {
    setLlmLoading(true); setLlmModelsErr('')
    try {
      const r = await api.getLlmSettings(provider)
      setLlmModels(r.models || [])
      if (!r.models_ok && r.models_error) setLlmModelsErr(r.models_error)
      setLlmModel(prev => prev || r.model || r.default_model || '')
    } catch(e:any) {
      setLlmModels([])
      setLlmModelsErr(e.message)
    } finally { setLlmLoading(false) }
  }

  useEffect(() => { loadModels(llmProvider) }, [llmProvider])

  async function save(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setMsg('')
    try {
      await api.updateSettings({ theme, background_pref: bg, timezone, locale: lang, llm_provider: llmProvider, llm_model: llmModel || null })
      localStorage.setItem('theme', theme); localStorage.setItem('bg', bg)
      localStorage.setItem('locale', lang)
      setLocale(lang)
      await onSaved()
      applyTheme({ ...user, theme, background_pref: bg } as User)
      setMsg(t('settings.saved'))
    } catch(e:any){ setErr(e.message) }
  }

  async function refreshSignalStatus() {
    try {
      const st = await api.signalStatus()
      setSignalLink(st)
      return st
    } catch (e:any) {
      setSignalLink({ status: 'error', message: e.message })
      return null
    }
  }

  useEffect(() => { refreshSignalStatus() }, [])

  useEffect(() => {
    if (!signalLink || signalLink.status !== 'linking') return
    const id = window.setInterval(async () => {
      const st = await refreshSignalStatus()
      if (st && st.status !== 'linking') window.clearInterval(id)
    }, 2500)
    return () => window.clearInterval(id)
  }, [signalLink?.status])

  async function startSignalLink(force=false) {
    setErr(''); setSignalMsg(''); setSignalBusy(true)
    try {
      const st = await api.signalLinkStart(force)
      setSignalLink(st)
      if (st?.linked) setSignalMsg(t('settings.signal_linked'))
    } catch(e:any) {
      setErr(e.message)
    } finally {
      setSignalBusy(false)
    }
  }

  async function saveSignal(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setSignalMsg('')
    try {
      await api.updateProfile({ signal_account: signalAccount.trim() })
      await onSaved()
      setSignalMsg(t('settings.signal_saved'))
      // Start/show linking QR after saving a non-empty account.
      if (signalAccount.trim()) {
        await startSignalLink(false)
      } else {
        setSignalLink(null)
      }
    } catch(e:any){ setErr(e.message) }
  }

  return (
    <div className="grid two">
      <div className="card">
        <h2>{t('settings.title')}</h2>
        {err && <div className="error">{err}</div>}
        {msg && <div className="success">{msg}</div>}
        <form onSubmit={save}>
          <label>{t('settings.language')}</label>
          <select value={lang} onChange={e=>setLang(e.target.value as 'en'|'pl')}>
            <option value="en">{t('settings.language.en')}</option>
            <option value="pl">{t('settings.language.pl')}</option>
          </select>
          <label>{t('settings.theme')}</label>
          <select value={theme} onChange={e=>setTheme(e.target.value)}>
            <option value="system">{t('settings.theme.system')}</option>
            <option value="light">{t('settings.theme.light')}</option>
            <option value="dark">{t('settings.theme.dark')}</option>
          </select>
          <label>{t('settings.background')}</label>
          <select value={bg} onChange={e=>setBg(e.target.value)}>
            <option value="default">{t('settings.bg.default')}</option>
            <option value="ocean">{t('settings.bg.ocean')}</option>
            <option value="forest">{t('settings.bg.forest')}</option>
            <option value="sunset">{t('settings.bg.sunset')}</option>
            <option value="city-night">{t('settings.bg.city')}</option>
          </select>
          <label>{t('settings.timezone')}</label>
          <input value={timezone} onChange={e=>setTimezone(e.target.value)} />

          <h3 style={{marginTop:16}}>{t('settings.llm_title')}</h3>
          <label>{t('settings.llm_provider')}</label>
          <select value={llmProvider} onChange={e=>{ setLlmProvider(e.target.value); setLlmModel('') }}>
            <option value="opencode">OpenCode (CLI)</option>
            <option value="ollama">Ollama (CLI)</option>
          </select>
          <label>{t('settings.llm_model')} {llmLoading ? t('settings.llm_loading') : ''}</label>
          {llmModels.length > 0 ? (
            <select value={llmModel} onChange={e=>setLlmModel(e.target.value)}>
              <option value="">{t('settings.llm_default')}</option>
              {llmModels.map(m => <option key={m} value={m}>{m}</option>)}
            </select>
          ) : (
            <input value={llmModel} onChange={e=>setLlmModel(e.target.value)} placeholder="e.g. qwen3.8:latest or opencode/big-pickle" />
          )}
          {llmModelsErr && <div className="muted small" style={{marginTop:6}}>{t('settings.llm_models_error')} {llmModelsErr}</div>}
          <div className="muted small" style={{marginTop:6}}>{t('settings.llm_note')}</div>

          <div className="row" style={{marginTop:12}}><button className="primary" type="submit">{t('settings.save')}</button></div>
        </form>
      </div>
      <div className="card">
        <h2>{t('settings.account')}</h2>
        <p><strong>{t('settings.user')}</strong> {user.display_name}</p>
        <p><strong>{t('settings.email')}</strong> {user.email}</p>
        <p><strong>{t('settings.role')}</strong> {user.role}</p>
        <h3>{t('settings.signal_title')}</h3>
        {signalMsg && <div className="success">{signalMsg}</div>}
        <form onSubmit={saveSignal}>
          <label>{t('settings.signal_label')}</label>
          <input value={signalAccount} onChange={e=>setSignalAccount(e.target.value)} placeholder="+48500600700 or UUID (ACI)" />
          <div className="row" style={{marginTop:8, gap:8, flexWrap:'wrap'}}>
            <button type="submit" disabled={signalBusy}>{t('settings.signal_save')}</button>
            <button type="button" onClick={()=>startSignalLink(false)} disabled={signalBusy || !signalAccount.trim()}>{t('settings.signal_link')}</button>
            <button type="button" onClick={()=>startSignalLink(true)} disabled={signalBusy || !signalAccount.trim()}>{t('settings.signal_new_qr')}</button>
            <button type="button" onClick={refreshSignalStatus} disabled={signalBusy}>{t('settings.signal_refresh')}</button>
          </div>
        </form>
        {signalLink && (
          <div style={{marginTop:12}}>
            <p className="small"><strong>{t('settings.signal_status')}</strong> {signalLink.linked ? t('settings.signal_linked') : (signalLink.status || 'unknown')}</p>
            {signalLink.message && <p className="muted small">{signalLink.message}</p>}
            {signalLink.device_name && <p className="muted small">{t('settings.signal_device_name')} <code>{signalLink.device_name}</code></p>}
            {signalLink.uri && (
              <div style={{marginTop:10, padding:12, border:'1px solid var(--border)', borderRadius:8, display:'inline-block', background:'#fff'}}>
                <QRCodeSVG value={signalLink.uri} size={220} includeMargin />
              </div>
            )}
            {signalLink.uri && <p className="muted small" style={{marginTop:8}}>{t('settings.signal_scan_hint')}</p>}
          </div>
        )}
        <p className="muted small">{t('settings.signal_note')}</p>
        <p className="muted small">{t('settings.reset_note')}</p>
      </div>
    </div>
  )
}
