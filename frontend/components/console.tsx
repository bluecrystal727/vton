"use client";

import {
  ArrowRight, Boxes, ChevronDown, ClipboardCheck, Clock3, Layers, LayoutDashboard, LogOut, Menu, Store, X,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/router";
import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError, send, type Account, type Session } from "./api";
import Dashboard from "./dashboard";
import History from "./history";
import Products from "./products";
import Reviews from "./reviews";
import Stores from "./stores";
import { Busy, Empty, Notice } from "./ui";

const adminLinks = [
  { href: "/admin/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/admin/products", label: "Products", icon: Boxes },
  { href: "/admin/stores", label: "Stores", icon: Store },
  { href: "/admin/history", label: "History", icon: Clock3 },
  { href: "/review", label: "Review queue", icon: ClipboardCheck },
];
const reviewerLinks = adminLinks.slice(-1);
const storeLinks = [
  { href: "/store/products", label: "My products", icon: Boxes },
  { href: "/store/history", label: "Try-on history", icon: Clock3 },
];
const roleLabels = { admin: "Administrator", reviewer: "Reviewer", store: "Store member" };

function home(role: Account["role"]) {
  return role === "store" ? "/store/products" : role === "reviewer" ? "/review" : "/admin/dashboard";
}

function Brand() {
  return <div className="brand"><div className="brand-mark"><Layers size={22} strokeWidth={2.3} /></div><strong>Fitting Room</strong></div>;
}

function Login({ successful }: { successful: (account: Account) => void }) {
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setWorking(true); setError("");
    try { successful(await send<Account>("/auth/login", fields)); }
    catch (failure) { setError((failure as Error).message); }
    finally { setWorking(false); }
  }

  return <div className="login-layout">
    <div className="login-panel">
      <Brand />
      <div className="login-content">
        <h1>Sign in</h1>
        <p>Use your workspace account to continue.</p>
        <form className="stack" onSubmit={submit}>
          <Notice message={error} />
          <label>Email address<input name="email" type="email" autoComplete="username" required autoFocus placeholder="you@example.com" /></label>
          <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
          <button className="button primary" disabled={working}>{working ? "Signing in…" : "Sign in"} <ArrowRight size={17} /></button>
        </form>
      </div>
    </div>
    <div className="login-visual" aria-hidden="true"><div className="login-outline first" /><div className="login-outline second" /><div className="login-outline third" /><Layers size={72} strokeWidth={1.15} /></div>
  </div>;
}

export default function Console() {
  const router = useRouter();
  const pathname = router.asPath.split(/[?#]/, 1)[0];
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [sessionError, setSessionError] = useState("");
  const [sessionVersion, setSessionVersion] = useState(0);
  const [storeId, setStoreId] = useState<number | undefined>();
  const [menuOpen, setMenuOpen] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  const selectedStore = session?.stores.find((store) => store.id === storeId) ?? session?.stores[0];

  useEffect(() => {
    const controller = new AbortController();
    api<Session>("/auth/me", { signal: controller.signal }).then((account) => {
      setSession(account); setSessionError("");
    }).catch((error) => {
      if (controller.signal.aborted) return;
      setSession(null);
      setSessionError(error instanceof ApiError && error.status === 401 ? "" : error.message);
    });
    return () => controller.abort();
  }, [sessionVersion]);

  const links = session?.role === "admin" ? adminLinks : session?.role === "reviewer" ? reviewerLinks : storeLinks;
  const current = links.find((link) => pathname === link.href);
  useEffect(() => {
    if (router.isReady && session && !current) void router.replace(home(session.role));
  }, [session, current, router]);

  async function signOut() {
    try {
      await api("/auth/logout", { method: "POST" });
      setSession(null); setStoreId(undefined); setLogoutError(""); router.replace("/login");
    } catch (error) { setLogoutError((error as Error).message); }
  }

  if (session === undefined || (session && !current)) return <div className="full-center"><Busy /></div>;
  if (!session) return <>
    {sessionError && <div className="connection-error"><Notice message={sessionError} /></div>}
    <Login successful={(account) => { setSession(undefined); setSessionVersion((value) => value + 1); router.replace(home(account.role)); }} />
  </>;

  const workspace = session.role === "admin" ? "Administration" : session.role === "reviewer" ? "Moderation" : "Store portal";
  const initials = session.name.trim().split(/\s+/).slice(0, 2).map((word) => word[0]?.toUpperCase()).join("");
  return <div className="app-shell">
    {menuOpen && <button className="mobile-backdrop" aria-label="Close menu" onClick={() => setMenuOpen(false)} />}
    <aside className={"sidebar" + (menuOpen ? " open" : "")}>
      <div className="sidebar-brand"><Brand /><button className="icon-button mobile-only" aria-label="Close menu" onClick={() => setMenuOpen(false)}><X size={20} /></button></div>
      <nav aria-label={workspace} className="navigation">
        <span className="nav-label">{workspace}</span>
        {links.map(({ href, icon: Icon, label }) => <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}
          className={pathname === href ? "nav-link selected" : "nav-link"} onClick={() => setMenuOpen(false)}>
          <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
        </Link>)}
      </nav>
      <div className="sidebar-footer">
        <div className="avatar">{initials}</div>
        <div className="account-label"><strong>{session.name}</strong><span>{roleLabels[session.role]}</span></div>
        <button className="icon-button logout" aria-label="Sign out" title="Sign out" onClick={signOut}><LogOut size={17} /></button>
      </div>
    </aside>
    <div className="main-column">
      <header className="topbar">
        <button className="icon-button mobile-only" aria-label="Open menu" onClick={() => setMenuOpen(true)}><Menu size={21} /></button>
        <div className="breadcrumbs"><span>{workspace}</span><span className="crumb-divider">/</span><strong>{current?.label}</strong></div>
        {selectedStore && <div className="workspace-store">
          <Store size={16} />
          {session.stores.length > 1
            ? <><select aria-label="Current store" value={selectedStore.id} onChange={(e) => setStoreId(Number(e.target.value))}>
              {session.stores.map((store) => <option key={store.id} value={store.id}>{store.name}</option>)}
            </select><ChevronDown size={15} /></>
            : <span>{selectedStore.name}</span>}
        </div>}
      </header>
      <main id="main" className="main-content">
        <Notice message={logoutError} />
        {session.role === "store" && !selectedStore ? <Empty title="No store is assigned" detail="Ask your administrator to add your account to a store." /> : null}
        {pathname === "/admin/dashboard" && <Dashboard />}
        {pathname === "/admin/stores" && <Stores />}
        {pathname === "/review" && <Reviews />}
        {pathname === "/admin/products" && <Products key="admin-products" />}
        {pathname === "/store/products" && selectedStore && <Products key={selectedStore.id} storeId={selectedStore.id} />}
        {pathname === "/admin/history" && <History key="admin-history" />}
        {pathname === "/store/history" && selectedStore && <History key={selectedStore.id} storeId={selectedStore.id} />}
      </main>
    </div>
  </div>;
}
