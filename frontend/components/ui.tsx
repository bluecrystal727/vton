"use client";

import { ChevronLeft, ChevronRight, ImageIcon, Inbox, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { words, type PageData, type StoreOption } from "./api";

export function Heading({ title, description, actions }: {
  title: string; description: string; actions?: ReactNode;
}) {
  return <div className="page-heading">
    <div><h1>{title}</h1><p>{description}</p></div>
    {actions && <div className="button-group">{actions}</div>}
  </div>;
}

export function Notice({ message, tone = "error" }: { message: string; tone?: "error" | "success" }) {
  return message ? <div role={tone === "error" ? "alert" : "status"} className={"notice " + tone}>{message}</div> : null;
}

export function Busy() {
  return <div className="loading" role="status"><span className="spinner" /> Loading…</div>;
}

export function Empty({ title, detail }: { title: string; detail?: string }) {
  return <div className="empty"><div className="empty-icon"><Inbox size={23} /></div>
    <strong>{title}</strong>{detail && <p>{detail}</p>}
  </div>;
}

const positive = ["published", "active", "succeeded", "enabled"];
const warning = ["pending", "processing", "expiring"];
const negative = ["rejected", "failed", "revoked"];

export function Badge({ value }: { value: string }) {
  const style = positive.includes(value) ? "positive" : warning.includes(value) ? "warning" : negative.includes(value) ? "negative" : "neutral";
  return <span className={"badge " + style}><i />{words(value)}</span>;
}

export function StoreSelect({ value, onChange, stores, placeholder = "All stores" }: {
  value: string; onChange: (value: string) => void; stores: StoreOption[]; placeholder?: string;
}) {
  return <select aria-label="Store" value={value} onChange={(event) => onChange(event.target.value)}>
    <option value="">{placeholder}</option>
    {stores.map((store) => <option key={store.id} value={store.id}>{store.name}</option>)}
  </select>;
}

export function Pagination({ data, onPage }: { data: PageData<unknown>; onPage: (page: number) => void }) {
  const last = Math.max(1, Math.ceil(data.total / data.page_size));
  const first = data.total && data.items.length ? ((data.page - 1) * data.page_size) + 1 : 0;
  return <div className="pagination">
    <span>{first ? first + "–" + (first + data.items.length - 1) : "0"} of {data.total.toLocaleString()}</span>
    <div>
      <button className="icon-button" aria-label="Previous page" disabled={data.page <= 1} onClick={() => onPage(data.page - 1)}><ChevronLeft size={18} /></button>
      <span>Page {data.page} of {last}</span>
      <button className="icon-button" aria-label="Next page" disabled={data.page >= last} onClick={() => onPage(data.page + 1)}><ChevronRight size={18} /></button>
    </div>
  </div>;
}

export function Modal({ title, children, onClose, wide = false }: {
  title: string; children: ReactNode; onClose: () => void; wide?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const element = dialog.current;
    if (element && !element.open) element.showModal();
    return () => { if (element?.open) element.close(); };
  }, []);
  return <dialog ref={dialog} className={wide ? "modal wide" : "modal"} aria-labelledby={titleId} onCancel={(event) => { event.preventDefault(); onClose(); }}>
    <div className="modal-header"><h2 id={titleId}>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Close"><X size={21} /></button></div>
    <div className="modal-body">{children}</div>
  </dialog>;
}

export function Thumbnail({ url, alt, large = false }: { url: string | null; alt: string; large?: boolean }) {
  const [failedUrl, setFailedUrl] = useState<string>();
  return <div className={large ? "thumbnail large" : "thumbnail"}>
    {url && url !== failedUrl ? <img src={url} alt={alt} loading="lazy" onError={() => setFailedUrl(url)} />
      : <ImageIcon size={large ? 32 : 17} role="img" aria-label="Image unavailable" />}
  </div>;
}

export function SearchField({ value, change, placeholder }: {
  value: string; change: (value: string) => void; placeholder: string;
}) {
  return <input className="search-input" type="search" aria-label={placeholder} placeholder={placeholder}
    value={value} onChange={(event) => change(event.target.value)} />;
}
