"use client";

import { ArrowRight, Check, X } from "lucide-react";
import { useState } from "react";
import { dateLabel, send, useData, words, type PageData, type Product, type ReviewDetail, type ReviewStatus } from "./api";
import { Badge, Busy, Empty, Heading, Modal, Notice, Pagination, Thumbnail } from "./ui";

function ReviewModal({ id, close, changed }: { id: number; close: () => void; changed: (message: string) => void }) {
  const { data, error } = useData<ReviewDetail>("/console/reviews/" + id);
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState("");
  async function decide(decision: "published" | "rejected") {
    setSaving(true); setActionError("");
    try {
      await send("/console/reviews/" + id, { decision, note });
      changed(decision === "published" ? "Product published." : "Product rejected. The store can see your note.");
    } catch (failure) { setActionError((failure as Error).message); }
    finally { setSaving(false); }
  }

  return <Modal title={data?.name ?? "Review submission"} onClose={close} wide>
    <Notice message={error || actionError} />
    {!data && !error && <Busy />}
    {data && <>
      <div className="detail-grid"><Thumbnail url={data.image_url} alt={data.name} large />
        <div className="stack small-gap"><Badge value={data.status} />
          <div><strong>Store</strong><p>{data.store_name}</p></div>
          <div><strong>Store product ID</strong><p>{data.external_id}</p></div>
          <div><strong>Garment</strong><p>{words(data.category)} · {words(data.photo_type)}</p></div>
        </div>
      </div>
      {data.decisions.length > 0 && <section className="section-spaced">
        <h3>Review decisions</h3><ul className="decisions">{data.decisions.map((decision) => <li key={decision.version_id}>
          <Badge value={decision.decision} /><div><strong>{decision.reviewer}</strong><small>{dateLabel(decision.time, true)}</small>
            {decision.note && <p>{decision.note}</p>}</div>
        </li>)}</ul>
      </section>}
      {data.status === "pending" && <div className="section-spaced stack">
        <label>Review note<textarea value={note} maxLength={1500} onChange={(event) => setNote(event.target.value)}
          placeholder="Explain what the store should change if you reject this submission." /></label>
        <div className="form-actions"><button className="button danger" disabled={saving || !note.trim()} onClick={() => decide("rejected")}><X size={17} /> Reject</button>
          <button className="button primary" disabled={saving} onClick={() => decide("published")}><Check size={17} /> Publish</button></div>
      </div>}
    </>}
  </Modal>;
}

export default function Reviews() {
  const [status, setStatus] = useState<ReviewStatus>("pending");
  const [page, setPage] = useState(1);
  const [version, refresh] = useState(0);
  const [item, setItem] = useState<number>();
  const [message, setMessage] = useState("");
  const { data, error } = useData<PageData<Product>>("/console/reviews?status=" + status + "&page=" + page, version);
  return <>
    <Heading title="Review queue" description="Review garments and decide which products stores can use for try-on." />
    <Notice message={error} /><Notice tone="success" message={message} />
    <section className="panel">
      <div className="tabs" aria-label="Filter reviews">{(["pending", "published", "rejected"] as const).map((value) =>
        <button className={status === value ? "tab current" : "tab"} aria-pressed={status === value} key={value}
          onClick={() => { setStatus(value); setPage(1); }}>{words(value)}</button>)}</div>
      {!data && !error && <Busy />}
      {data && data.items.length === 0 && <Empty title={"No " + status + " submissions"} detail={status === "pending" ? "New store submissions will appear here." : undefined} />}
      {!!data?.items.length && <div className="table-scroll"><table className="data-table">
        <thead><tr><th>Product</th><th>Store</th><th>Garment type</th><th>Submitted</th><th className="right">Actions</th></tr></thead>
        <tbody>{data.items.map((product) => <tr key={product.version_id}>
          <td><div className="entity"><Thumbnail url={product.image_url} alt={product.name} /><div>
            <button className="link-button cell-title" onClick={() => setItem(product.version_id)}>{product.name}</button><small>{product.external_id}</small></div></div></td>
          <td>{product.store_name}</td><td>{words(product.category)}</td><td>{dateLabel(product.created_at, true)}</td>
          <td className="right"><button className="button compact" onClick={() => setItem(product.version_id)}>
            {status === "pending" ? "Review" : "View"} <ArrowRight size={15} />
          </button></td>
        </tr>)}</tbody>
      </table></div>}
      {data && data.total > 0 && <Pagination data={data} onPage={setPage} />}
    </section>
    {item && <ReviewModal id={item} close={() => setItem(undefined)} changed={(text) => {
      setItem(undefined); setMessage(text); setPage(1); refresh((value) => value + 1);
    }} />}
  </>;
}
