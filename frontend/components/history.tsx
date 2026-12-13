"use client";

import { ArrowDownToLine, ArrowRight, RefreshCw } from "lucide-react";
import { useState } from "react";
import { dateLabel, query, useData, words, type Job, type PageData, type Store } from "./api";
import { Badge, Busy, Empty, Heading, Modal, Notice, Pagination, SearchField, StoreSelect, Thumbnail } from "./ui";

function JobDetail({ id, close }: { id: string; close: () => void }) {
  const { data, error } = useData<Job>("/console/history/" + id);
  return <Modal title="Try-on details" onClose={close} wide>
    <Notice message={error || data?.error || ""} />
    {!data && !error && <Busy />}
    {data && <div className="stack">
      <div className="job-header"><div><h3>{data.product_name}</h3><p>{data.store_name} · {data.product_id}</p></div><Badge value={data.status} /></div>
      <div className="history-images">
        {[[data.person_url, "Shopper photo"], [data.garment_url, "Garment image"], [data.result_url, "Generated result"]].map(([url, label]) =>
          <figure key={label}><Thumbnail url={url} alt={label ?? "Image"} large /><figcaption>{label}</figcaption></figure>)}
      </div>
      <dl className="metadata">
        <div><dt>Shopper ID</dt><dd>{data.shopper_id}</dd></div><div><dt>Requested</dt><dd>{dateLabel(data.created_at, true)}</dd></div>
        <div><dt>Completed</dt><dd>{dateLabel(data.completed_at, true)}</dd></div><div><dt>Inference</dt><dd>{data.inference_version ?? "—"}</dd></div>
        <div><dt>Request ID</dt><dd className="anywhere">{data.id}</dd></div>
        {Object.entries(data.shopper_info).map(([key, value]) => <div key={key}><dt>{words(key)}</dt><dd>{value}</dd></div>)}
      </dl>
      {data.result_url && <div className="form-actions"><a className="button primary" href={data.result_url + "?download=true"}>
        <ArrowDownToLine size={17} /> Download result</a></div>}
    </div>}
  </Modal>;
}

export default function History({ storeId }: { storeId?: number }) {
  const [store, setStore] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [after, setAfter] = useState("");
  const [before, setBefore] = useState("");
  const [page, setPage] = useState(1);
  const [version, refresh] = useState(0);
  const [job, setJob] = useState<string>();
  const { data: stores, error: storesError } = useData<Store[]>(storeId === undefined ? "/console/stores?state=all" : null);
  const { data, error } = useData<PageData<Job>>("/console/history?" + query({ store_id: storeId ?? store, search, status, after, before, page }), version);
  function change(setter: (value: string) => void, value: string) { setter(value); setPage(1); }
  return <>
    <Heading title={storeId === undefined ? "Try-on history" : "My try-on history"}
      description="Track requests, generation status, and the images used for each try-on."
      actions={<button className="button" onClick={() => refresh((value) => value + 1)}><RefreshCw size={16} /> Refresh</button>} />
    <Notice message={error || storesError} />
    <section className="panel">
      <div className="filters">
        <SearchField value={search} change={(value) => change(setSearch, value)} placeholder="Search shopper or product" />
        {storeId === undefined && <StoreSelect stores={stores ?? []} value={store} onChange={(value) => change(setStore, value)} />}
        <select aria-label="Job status" value={status} onChange={(event) => change(setStatus, event.target.value)}>
          <option value="">All statuses</option>{["queued", "processing", "succeeded", "failed"].map((value) => <option value={value} key={value}>{words(value)}</option>)}
        </select>
        <label className="date-filter">From<input type="date" value={after} onChange={(e) => change(setAfter, e.target.value)} /></label>
        <label className="date-filter">Through<input type="date" value={before} onChange={(e) => change(setBefore, e.target.value)} /></label>
      </div>
      {!data && !error && <Busy />}
      {data?.items.length === 0 && <Empty title="No matching try-ons" detail="Requests will appear here after an e-shop submits a try-on." />}
      {!!data?.items.length && <div className="table-scroll"><table className="data-table">
        <thead><tr><th>Product</th>{storeId === undefined && <th>Store</th>}<th>Shopper</th><th>Status</th><th>Requested</th><th className="right">Actions</th></tr></thead>
        <tbody>{data.items.map((item) => <tr key={item.id}>
          <td><div className="entity"><Thumbnail url={item.garment_url} alt={item.product_name} /><div>
            <button className="link-button cell-title" onClick={() => setJob(item.id)}>{item.product_name}</button><small>{item.product_id}</small></div></div></td>
          {storeId === undefined && <td>{item.store_name}</td>}<td>{item.shopper_id}</td>
          <td><Badge value={item.status} /></td><td>{dateLabel(item.created_at, true)}</td>
          <td className="right"><button className="button compact" onClick={() => setJob(item.id)}>Details <ArrowRight size={15} /></button></td>
        </tr>)}</tbody>
      </table></div>}
      {data && data.total > 0 && <Pagination data={data} onPage={setPage} />}
    </section>
    {job && <JobDetail id={job} close={() => setJob(undefined)} />}
  </>;
}
