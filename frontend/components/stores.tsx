"use client";

import { CalendarDays, Copy, KeyRound, Plus, UserRoundPlus, Users } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, dateLabel, send, useData, type Account, type Key, type Store, type StoreDetail } from "./api";
import { Badge, Busy, Empty, Heading, Modal, Notice, SearchField } from "./ui";

function StoreForm({ store, saved }: { store?: Store; saved: (store: Store) => void }) {
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setWorking(true);
    const fields = new FormData(event.currentTarget);
    const data = {
      name: fields.get("name"), url: fields.get("url"), contact_number: fields.get("contact_number"),
      allowed_ips: String(fields.get("allowed_ips") ?? "").split(/[\s,]+/).filter(Boolean),
      enabled: fields.has("enabled"),
    };
    try {
      const value = await send<Store>(store ? "/console/stores/" + store.id : "/console/stores", data, store ? "PUT" : "POST");
      saved(value);
    } catch (failure) { setError((failure as Error).message); }
    finally { setWorking(false); }
  }
  return <form className="stack" onSubmit={save}>
    <Notice message={error} />
    <div className="form-grid">
      <label>Store name<input name="name" maxLength={140} required defaultValue={store?.name} /></label>
      <label>Website URL<input name="url" type="url" required placeholder="https://shop.example" defaultValue={store?.url} /></label>
      <label>Contact number<input name="contact_number" type="tel" maxLength={60} defaultValue={store?.contact_number} /></label>
      <label className="check-label"><input name="enabled" type="checkbox" defaultChecked={store?.enabled ?? true} /> Enable API access and submissions</label>
    </div>
    <label>Allowed source IPs<textarea name="allowed_ips" rows={2} defaultValue={store?.allowed_ips.join("\n")}
      placeholder="For example, 192.168.1.40" /><small>Enter the e-shop backend’s IP address or CIDR range, one per line.</small>
    </label>
    <div className="form-actions"><button className="button primary" disabled={working}>{working ? "Saving…" : store ? "Save changes" : "Create store"}</button></div>
  </form>;
}

function Accounts({ storeId }: { storeId?: number }) {
  const [version, refresh] = useState(0);
  const [open, setOpen] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const { data, error: loadError } = useData<Account[]>("/console/accounts" + (storeId ? "?store_id=" + storeId : ""), version);
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setWorking(true); setError("");
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    try {
      await send("/console/accounts", { ...fields, role: storeId ? "store" : "reviewer", store_id: storeId ?? null });
      refresh((value) => value + 1); setOpen(false);
    } catch (failure) { setError((failure as Error).message); }
    finally { setWorking(false); }
  }
  async function change(account: Account) {
    setWorking(true); setError("");
    try {
      await api("/console/accounts/" + account.id + "/enabled?enabled=" + !account.enabled, { method: "PATCH" });
      refresh((value) => value + 1);
    } catch (failure) { setError((failure as Error).message); }
    finally { setWorking(false); }
  }
  return <section className="stack small-gap">
    <div className="section-heading"><div><h3>{storeId ? "Store staff" : "Reviewer accounts"}</h3>
      <p>{storeId ? "Staff can access this store’s products and try-ons." : "Reviewers can publish or reject product submissions."}</p></div>
      <button type="button" className="button compact" onClick={() => { setOpen(!open); setError(""); }}>
        <UserRoundPlus size={16} /> {open ? "Cancel" : "Add account"}
      </button>
    </div>
    <Notice message={error || loadError} />
    {open && <form className="stack account-form" onSubmit={create}>
      <div className="form-grid"><label>Name<input name="name" maxLength={140} required /></label>
        <label>Email<input name="email" type="email" required /></label>
        <label>Initial password<input name="password" type="password" minLength={12} autoComplete="new-password" required /></label></div>
      <div className="form-actions"><button className="button primary compact" disabled={working}>Create account</button></div>
    </form>}
    {!data && !loadError && <Busy />}
    {data?.length === 0 && <p className="muted">No accounts added.</p>}
    {!!data?.length && <ul className="rows">{data.map((account) => <li key={account.id}>
      <div><strong>{account.name}</strong><small>{account.email}</small></div>
      <Badge value={account.enabled ? "enabled" : "disabled"} />
      <button type="button" className="button compact" disabled={working} onClick={() => change(account)}>{account.enabled ? "Disable" : "Enable"}</button>
    </li>)}</ul>}
  </section>;
}

function Access({ store, updated }: { store: StoreDetail; updated: () => void }) {
  const [start, setStart] = useState(new Date().toISOString().slice(0, 10));
  const [months, setMonths] = useState(1);
  const [key, setKey] = useState("");
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const [confirmation, setConfirmation] = useState<number>();
  const url = "/console/stores/" + store.id;
  const proposed = new Date(start + "T00:00:00Z");
  const targetMonth = proposed.getUTCMonth() + months;
  const lastDay = new Date(Date.UTC(proposed.getUTCFullYear(), targetMonth + 1, 0)).getUTCDate();
  proposed.setUTCMonth(targetMonth, Math.min(lastDay, proposed.getUTCDate()));
  async function change(action: () => Promise<unknown>) {
    setWorking(true); setError("");
    try { await action(); updated(); }
    catch (failure) { setError((failure as Error).message); }
    finally { setWorking(false); }
  }
  function period(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void change(() => send(url + "/periods", { start_date: start, months }));
  }
  function issue() {
    void change(async () => {
      const result = await api<Key & { secret: string }>(url + "/keys", { method: "POST" });
      setKey(result.secret); setCopied(false);
    });
  }
  async function copy() {
    try { await navigator.clipboard.writeText(key); setCopied(true); }
    catch { setError("Clipboard access is unavailable. Select the key and copy it manually."); }
  }
  return <div className="stack">
    <Notice message={error} />
    <section className="stack small-gap">
      <div className="section-heading"><div><h3>Paid access</h3><p>Access dates start at midnight UTC. The end date is exclusive.</p></div><CalendarDays size={20} /></div>
      <form className="stack account-form" onSubmit={period}>
        <div className="form-grid"><label>Start date (UTC)<input type="date" value={start} onChange={(e) => setStart(e.target.value)} required /></label>
          <label>Months<select value={months} onChange={(e) => setMonths(Number(e.target.value))}>
            {Array.from({ length: 36 }, (_, i) => i + 1).map((value) => <option value={value} key={value}>{value}</option>)}
          </select></label></div>
        <div className="split-line"><span>{Number.isNaN(proposed.getTime()) ? "Choose a start date" : "Ends " + proposed.toISOString().slice(0, 10) + " UTC"}</span>
          <button className="button primary compact" disabled={working}>Add paid period</button>
        </div>
      </form>
      {store.periods.length === 0 ? <p className="muted">No paid periods added.</p> : <ul className="rows">
        {store.periods.map((term) => <li key={term.id}><div><strong>{term.starts_at.slice(0, 10)} to {term.ends_at.slice(0, 10)} UTC</strong></div></li>)}
      </ul>}
    </section>
    <section className="stack small-gap">
      <div className="section-heading"><div><h3>API keys</h3><p>Issue a new key for the store’s e-shop backend. Revoke older keys after rotation.</p></div>
        <button type="button" className="button compact" disabled={working} onClick={issue}><KeyRound size={16} /> Generate key</button>
      </div>
      {key && <div className="one-time-key"><label>Copy this key now<input aria-label="New API key" value={key} readOnly onFocus={(e) => e.currentTarget.select()} /></label>
        <button className="button compact" onClick={copy}><Copy size={15} /> {copied ? "Copied" : "Copy"}</button>
      </div>}
      {store.keys.length === 0 ? <p className="muted">No keys issued.</p> : <ul className="rows">
        {store.keys.map((item) => <li key={item.id}><div><strong><code>{item.prefix}…</code></strong><small>Issued {dateLabel(item.created_at, true)}</small></div>
          <Badge value={item.revoked_at ? "revoked" : "enabled"} />
          {!item.revoked_at && (confirmation === item.id ? <div className="button-group">
            <button className="button compact" onClick={() => setConfirmation(undefined)}>Cancel</button>
            <button className="button danger compact" disabled={working} onClick={() => change(async () => {
              await api(url + "/keys/" + item.id + "/revoke", { method: "POST" });
              setConfirmation(undefined);
            })}>Confirm revoke</button>
          </div> : <button className="button compact" onClick={() => setConfirmation(item.id)}>Revoke</button>)}
        </li>)}
      </ul>}
    </section>
  </div>;
}

function StoreSettings({ id, close, updated, archiveChanged }: {
  id: number; close: () => void; updated: () => void; archiveChanged: (archived: boolean) => void;
}) {
  const [version, refresh] = useState(0);
  const [view, setView] = useState("Details");
  const [message, setMessage] = useState("");
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [archiveError, setArchiveError] = useState("");
  const [working, setWorking] = useState(false);
  const { data, error } = useData<StoreDetail>("/console/stores/" + id, version);
  function changed() { refresh((value) => value + 1); updated(); }
  async function changeArchive(archived: boolean) {
    setArchiveError("");
    setWorking(true);
    try {
      await api(`/console/stores/${id}/archived?archived=${archived}`, { method: "PATCH" });
      archiveChanged(archived);
    } catch (failure) { setArchiveError((failure as Error).message); }
    finally { setWorking(false); }
  }
  return <Modal title={data?.name ?? "Store settings"} onClose={close} wide>
    <Notice message={error || archiveError} /><Notice message={message} tone="success" />
    {!data && !error && <Busy />}
    {data?.archived_at && <section className="stack small-gap">
      <div className="section-heading"><div><h3>Archived store</h3>
        <p>{data.url} · Archived {dateLabel(data.archived_at, true)}</p></div>
        <button className="button primary" onClick={() => changeArchive(false)} disabled={working}>Restore store</button>
      </div>
      <p className="muted">Restoring brings the store back with its existing products, staff, and access settings.</p>
    </section>}
    {data && !data.archived_at && <>
      <div className="tabs dialog-tabs" aria-label="Store settings">{["Details", "Access & keys", "Staff"].map((tab) =>
        <button className={view === tab ? "tab current" : "tab"} key={tab} aria-pressed={view === tab}
          disabled={working} onClick={() => { setView(tab); setMessage(""); setArchiveError(""); setConfirmArchive(false); }}>{tab}</button>)}</div>
      {view === "Details" && <div className="stack">
        <StoreForm store={data} saved={() => { changed(); setMessage("Store details saved."); }} />
        <section className="stack small-gap account-form">
          <div className="section-heading"><div><h3>Archive store</h3>
            <p>Archiving removes this store from the current list and stops API and portal access. Try-on history stays available to admins.</p>
          </div></div>
          <div className="form-actions">{confirmArchive ? <>
            <button className="button compact" onClick={() => { setConfirmArchive(false); setArchiveError(""); }} disabled={working}>Cancel</button>
            <button className="button danger compact" onClick={() => changeArchive(true)} disabled={working}>Confirm archive</button>
          </> : <button className="button danger compact" onClick={() => setConfirmArchive(true)}>Archive store</button>}</div>
        </section>
      </div>}
      {view === "Access & keys" && <Access store={data} updated={changed} />}
      {view === "Staff" && <Accounts storeId={id} />}
    </>}
  </Modal>;
}

export default function Stores() {
  const [search, setSearch] = useState("");
  const [version, refresh] = useState(0);
  const [list, setList] = useState<"current" | "archived">("current");
  const [modal, setModal] = useState<"new" | "reviewers" | number>();
  const [message, setMessage] = useState("");
  const { data, error } = useData<Store[]>("/console/stores?state=" + list, version);
  const visible = data?.filter((store) => (store.name + " " + store.url).toLowerCase().includes(search.toLowerCase().trim())) ?? [];
  return <>
    <Heading title="Stores" description="Manage e-shop accounts, paid access, and API credentials." actions={<>
      <button className="button" onClick={() => setModal("reviewers")}><Users size={17} /> Reviewer accounts</button>
      <button className="button primary" onClick={() => setModal("new")}><Plus size={19} /> Create store</button>
    </>} />
    <Notice message={error} /><Notice message={message} tone="success" />
    <section className="panel">
      <div className="tabs" aria-label="Store list">{(["current", "archived"] as const).map((state) =>
        <button className={list === state ? "tab current" : "tab"} key={state} aria-pressed={list === state}
          onClick={() => setList(state)}>{state === "current" ? "Current" : "Archived"}</button>)}</div>
      <div className="filters"><SearchField value={search} change={setSearch} placeholder="Search stores" /></div>
      {!data && !error && <Busy />}
      {data && !visible.length && <Empty title={search ? "No matching stores" : list === "archived" ? "No archived stores" : "No current stores"}
        detail={search ? "Try a different name or website." : list === "archived" ? "Archived stores appear here." : "Create a store to start onboarding."} />}
      {!!visible.length && <div className="table-scroll"><table className="data-table">
        <thead><tr><th>Store</th><th>Contact number</th><th>API status</th><th>Access ends</th><th>Allowed IPs</th><th className="right">Actions</th></tr></thead>
        <tbody>{visible.map((store) => <tr key={store.id}>
          <td><button className="link-button cell-title" onClick={() => setModal(store.id)}>{store.name}</button><small className="url-cell">{store.url}</small></td>
          <td>{store.contact_number || "—"}</td><td><Badge value={store.archived_at ? "archived" : !store.enabled ? "paused" : store.access_ends_at ? "enabled" : "unpaid"} /></td>
          <td>{store.access_ends_at ? store.access_ends_at.slice(0, 10) + " UTC" : "—"}</td><td>{store.allowed_ips.length}</td>
          <td className="right"><button className="button compact" onClick={() => setModal(store.id)}>Manage</button></td>
        </tr>)}</tbody>
      </table></div>}
    </section>
    {modal === "new" && <Modal title="Create store" onClose={() => setModal(undefined)}><StoreForm saved={(store) => {
      setMessage("Store created."); setList("current"); refresh((value) => value + 1); setModal(store.id);
    }} /></Modal>}
    {modal === "reviewers" && <Modal title="Reviewer access" onClose={() => setModal(undefined)} wide><Accounts /></Modal>}
    {typeof modal === "number" && <StoreSettings key={modal} id={modal} close={() => setModal(undefined)}
      updated={() => refresh((value) => value + 1)} archiveChanged={(archived) => {
        setMessage(archived ? "Store archived." : "Store restored."); setModal(undefined); refresh((value) => value + 1);
      }} />}
  </>;
}
