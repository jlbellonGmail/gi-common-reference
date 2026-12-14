// Tenant brand for this screen (RF-10): the session of the GI branding service (DESIGN-03 E3) says which tenant is
// active; its published revision is loaded with the installed @gi/theme-engine, which verifies every artifact
// against the manifest. Without a session, or if the brand cannot be loaded, the GI theme shipped in @gi/tokens
// applies and the page says so. Countries data stays global: no tenant id is ever sent to the Reference API.
import { createThemeEngine, loadAsset, readSystem, watchSystem, type ThemeEngine, type ThemeManifestV1, type UserPreferences } from '@gi/theme-engine';

export interface Membership { tenantId: string; role: 'branding-admin' | 'viewer'; name?: string }
export interface Session { backend: 'supabase' | 'pglite' | 'none'; signedIn: boolean; email?: string; tenantId: string | null; memberships: Membership[] }
export type BrandState =
  | { kind: 'tenant'; tenantId: string; name: string; revision: number; logo?: { url: string; alt: string } }
  | { kind: 'gi'; reason: 'no-service' | 'no-session' | 'no-membership' | 'no-revision' | 'unavailable' };

const TENANT = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const GI_BASE = (m: ThemeManifestV1) => `/countries/themes/gi/r${m.brandRevision}/`;
const TENANT_BASE = (m: ThemeManifestV1) => `/api/themes/${m.tenantId}/r${m.brandRevision}/`;

async function json(path: string, init?: RequestInit): Promise<{ status: number; body: unknown }> {
  const r = await fetch(path, { credentials: 'same-origin', ...init, headers: { accept: 'application/json', ...(init?.body ? { 'content-type': 'application/json' } : {}) } });
  let body: unknown;
  try { body = await r.json(); } catch { body = undefined; }
  return { status: r.status, body };
}

export async function readSession(): Promise<Session> {
  try {
    const { status, body } = await json('/api/branding/session');
    const b = body as (Partial<Omit<Session, 'backend'>> & { backend?: unknown; roles?: string[] }) | undefined;
    const backend = b?.backend === 'supabase' || b?.backend === 'pglite' ? b.backend : 'none';
    if (status !== 200 || backend === 'none') return { backend, signedIn: false, tenantId: null, memberships: [] };
    const tenantId = typeof b?.tenantId === 'string' && TENANT.test(b.tenantId) ? b.tenantId : null;
    // The pglite demo backend (simulated session) has no membership list: its session is the membership.
    const memberships = Array.isArray(b?.memberships)
      ? b.memberships.filter((m): m is Membership => typeof m?.tenantId === 'string' && TENANT.test(m.tenantId))
      : tenantId ? [{ tenantId, role: b?.roles?.includes('branding-admin') ? 'branding-admin' : 'viewer' } satisfies Membership] : [];
    return { backend, signedIn: true, email: typeof b?.email === 'string' ? b.email : undefined, tenantId, memberships };
  } catch {
    return { backend: 'none', signedIn: false, tenantId: null, memberships: [] };
  }
}

export const signIn = async (email: string, password: string) => (await json('/api/branding/login', { method: 'POST', body: JSON.stringify({ email, password }) })).status === 200;
/** True when the session ended; false when the branding service could not end it in Auth (it stays signed in). */
export const signOut = async (): Promise<boolean> => (await json('/api/branding/logout', { method: 'POST', body: '{}' }).catch(() => ({ status: 0 }))).status === 200;
/** Chooses the active tenant among the session's memberships; the branding service re-checks it on every request. */
export function chooseTenant(tenantId: string) {
  if (TENANT.test(tenantId)) document.cookie = `gi_sb_tenant=${encodeURIComponent(tenantId)}; Path=/; SameSite=Strict`;
}

export interface BrandController {
  engine: ThemeEngine;
  apply(session: Session): Promise<BrandState>;
  setScheme(scheme: 'system' | 'light' | 'dark'): Promise<void>;
  dispose(): void;
}

export async function createBrand(scope: HTMLElement, onError: (code: string) => void): Promise<BrandController> {
  // The GI theme shipped with this build (scripts/build.mjs copies its current manifest here). Without it the
  // caller shows the failure and still serves the catalog.
  const res = await fetch('/countries/themes/gi/manifest.json');
  if (!res.ok) throw new Error(`GI theme manifest: HTTP ${res.status}`);
  const gi = (await res.json()) as ThemeManifestV1;
  let allowed = 'gi';
  let logoUrl: string | undefined;
  let prefs: UserPreferences = { v: 1, scheme: 'system', contrast: 'system', motion: 'system' };
  const engine = createThemeEngine({
    scope, authorize: (t) => t === 'gi' || t === allowed, artifactBase: (m) => (m.tenantId === 'gi' ? GI_BASE(m) : TENANT_BASE(m)), fallback: gi,
    preferences: prefs, system: readSystem(window), onError: (e) => onError(e.code),
  });
  let stop = watchSystem(window, prefs, (s) => { void engine.setPreferences(prefs, s); });
  await engine.load(gi);

  const done = (state: BrandState) => { scope.dataset.giBrandRevision = state.kind === 'tenant' ? String(state.revision) : ''; return state; };
  const useGi = async (reason: Extract<BrandState, { kind: 'gi' }>['reason']) => { allowed = 'gi'; await engine.load(gi).catch(() => undefined); return done({ kind: 'gi', reason }); };

  async function apply(session: Session): Promise<BrandState> {
    if (logoUrl) { URL.revokeObjectURL(logoUrl); logoUrl = undefined; }
    if (session.backend === 'none') return useGi('no-service');
    if (!session.signedIn) return useGi('no-session');
    if (!session.tenantId) return useGi('no-membership');
    const tenantId = session.tenantId;
    allowed = tenantId;
    const name = session.memberships.find((m) => m.tenantId === tenantId)?.name ?? tenantId;
    const { status, body } = await json(`/api/themes/${tenantId}/active`).catch(() => ({ status: 0, body: undefined }));
    if (status !== 200 || typeof body !== 'object' || body === null || (body as ThemeManifestV1).tenantId !== tenantId) return useGi(status === 404 ? 'no-revision' : 'unavailable');
    const manifest = body as ThemeManifestV1;
    try { await engine.load(manifest); } catch { return useGi('unavailable'); }
    if (engine.manifest?.tenantId !== tenantId) return useGi('unavailable');
    // The logo is re-hashed against the manifest before it is shown; a mismatch shows no logo.
    const logo = await loadAsset(manifest, 'logo/light', TENANT_BASE(manifest)).catch(() => undefined);
    logoUrl = logo?.url;
    return done({ kind: 'tenant', tenantId, name, revision: manifest.brandRevision, ...(logo ? { logo } : {}) });
  }

  async function setScheme(scheme: 'system' | 'light' | 'dark') {
    prefs = { ...prefs, scheme };
    stop();
    stop = watchSystem(window, prefs, (s) => { void engine.setPreferences(prefs, s); });
    await engine.setPreferences(prefs, readSystem(window));
  }

  return { engine, apply, setScheme, dispose: () => { stop(); engine.dispose(); if (logoUrl) URL.revokeObjectURL(logoUrl); } };
}
