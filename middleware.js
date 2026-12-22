// Invite-only gate for theluthi.org (Vercel Routing Middleware).
// Every request except the login page and its config must carry a valid
// Supabase session in the tl_at cookie, which login.html sets after a magic link.
import { next, rewrite } from '@vercel/functions';

// The anon key is public by design (it is also in config.json). Vercel env vars override.
const SB_URL = process.env.SUPABASE_URL || 'https://ctwekfmjkxatixpfbour.supabase.co';
const SB_ANON = process.env.SUPABASE_ANON_KEY || 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImN0d2VrZm1qa3hhdGl4cGZib3VyIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTU4NzU0NTIsImV4cCI6MjExMTQ1MTQ1Mn0.eGQPSLeDecKBUWoP74WgcOrS5upxZOCa_yTwuC1qpZs';

// Hosts that vercel.json redirects to the apex: let them through so the redirect runs.
const PASS_HOSTS = new Set(['lindakura.org', 'www.lindakura.org', 'lindakura.theluthi.org', 'www.theluthi.org']);

// The admin app is a static shell with no data in it: Supabase only answers signed-in editors.
const ADMIN_HOST = 'admin.theluthi.org';
const isAdminFile = p => p === '/admin-sw.js' || p.startsWith('/admin/');

// Chanzo? (chanzo.theluthi.org) is public: its own app shell, plus only the files it needs. Nothing else on that host.
const CHANZO_HOST = 'chanzo.theluthi.org';
const CHANZO_FILES = ['/chanzo/', '/icons/', '/assets/fonts/', '/kuramaisha/icons/'];
const CHANZO_EXACT = new Set(['/chanzo-sw.js', '/config.json', '/data/credits.json', '/favicon.ico', '/robots.txt']);
// KuraMaisha (kuramaisha.theluthi.org) is public too: the same page as theluthi.org, which opens straight into
// KuraMaisha on this host. The·lu·thi and Electoral Watch stay behind the invite-only gate on theluthi.org.
const KM_HOST = 'kuramaisha.theluthi.org';
const KM_FILES = ['/kuramaisha/', '/icons/', '/assets/', '/data/', '/chanzo/icons/'];
const KM_EXACT = new Set(['/', '/index.html', '/config.json', '/sw.js', '/favicon.ico', '/robots.txt']);
export function kmRoute(pathname) {
  return KM_EXACT.has(pathname) || KM_FILES.some(f => pathname.startsWith(f)) ? 'file' : 'home';
}
export function chanzoRoute(pathname) {
  if (CHANZO_EXACT.has(pathname) || CHANZO_FILES.some(f => pathname.startsWith(f))) return 'file';
  if (pathname === '/privacy') return '/chanzo/privacy.html';
  if (pathname === '/' || /^\/\d{1,4}\/?$/.test(pathname)) return '/chanzo/index.html';   // an episode link, e.g. /1
  return 'home';
}

export const config = {
  matcher: ['/((?!login\\.html|config\\.json|favicon\\.ico|robots\\.txt|manifest\\.webmanifest|sw\\.js|icons/).*)'],
};

function cookie(request, name) {
  const raw = request.headers.get('cookie') || '';
  for (const part of raw.split(/;\s*/)) {
    const i = part.indexOf('=');
    if (i > 0 && part.slice(0, i) === name) return decodeURIComponent(part.slice(i + 1));
  }
  return null;
}

export async function hasSession(request, fetchImpl = fetch) {
  const token = cookie(request, 'tl_at');
  if (!token) return false;
  try {
    const r = await fetchImpl(SB_URL + '/auth/v1/user', {
      headers: { apikey: SB_ANON, Authorization: 'Bearer ' + token },
    });
    if (!r.ok) return false;
    const u = await r.json().catch(() => null);
    return !!u && !u.is_anonymous;          // an anonymous session is not an invitation
  } catch {
    return false;
  }
}

export default async function middleware(request) {
  const url = new URL(request.url);
  if (PASS_HOSTS.has(url.hostname)) return next();
  if (url.hostname === KM_HOST) return kmRoute(url.pathname) === 'file' ? next() : Response.redirect(new URL('/', url), 302);
  if (url.hostname === CHANZO_HOST) {
    const to = chanzoRoute(url.pathname);
    if (to === 'file') return next();
    return to === 'home' ? Response.redirect(new URL('/', url), 302) : rewrite(new URL(to, url));
  }
  if (isAdminFile(url.pathname)) return next();
  if (url.hostname === ADMIN_HOST) {
    if (url.pathname === '/data/reports/index.json') return next();  // titles and totals only; the repository is public
    return url.pathname === '/' ? rewrite(new URL('/admin/index.html', url)) : Response.redirect(new URL('/', url), 302);
  }
  if (await hasSession(request)) return next();
  const back = url.pathname + url.search;
  const to = new URL('/login.html', url);
  if (back && back !== '/') to.searchParams.set('next', back);
  return Response.redirect(to, 302);
}
