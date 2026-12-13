"use client";

import { ArrowDownToLine, FileUp, Plus, SlidersHorizontal } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, dateLabel, query, send, useData, words, type PageData, type Product, type Store } from "./api";
import { Badge, Busy, Empty, Heading, Modal, Notice, Pagination, SearchField, StoreSelect, Thumbnail } from "./ui";

const categories = { "tops": "Tops", "bottoms": "Bottoms", "one-pieces": "One-pieces" };
const photos = { "flat-lay": "Flat-lay", "model": "Model-worn" };

function ProductForm({ storeId, product, done, close }: {
  storeId: number; product?: Product; done: (message: string) => void; close: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = new FormData(event.currentTarget);
    setSaving(true); setError("");
    try {
      await api("/console/stores/" + storeId + "/products", { method: "POST", body });
      done("Product submitted for review.");
    } catch (failure) { setError((failure as Error).message); }
    finally { setSaving(false); }
  }
  return <form className="stack" onSubmit={submit}>
    <Notice message={error} />
    <div className="form-grid">
      <label>Store product ID<input name="external_id" defaultValue={product?.external_id} maxLength={120} readOnly={!!product} required /></label>
      <label>Product name<input name="name" defaultValue={product?.name} maxLength={160} required /></label>
      <label>Garment category<select name="category" defaultValue={product?.category ?? "tops"}>
        {Object.entries(categories).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      <label>Photo type<select name="photo_type" defaultValue={product?.photo_type ?? "flat-lay"}>
        {Object.entries(photos).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
    </div>
    <label className="drop-field"><FileUp size={23} /><strong>Garment image</strong><span>JPEG, PNG, or WebP, up to 8 MB</span>
      <input name="image" type="file" accept="image/jpeg,image/png,image/webp" required />
    </label>
    <div className="form-actions"><button className="button" type="button" onClick={close}>Cancel</button>
      <button className="button primary" disabled={saving}>{saving ? "Submitting…" : "Submit for review"}</button>
    </div>
  </form>;
}

type ImportResult = { preview: boolean; rows: { row: number; external_id: string; ok: boolean; error?: string }[] };

function ImportForm({ stores, done }: { stores: Store[]; done: () => void }) {
  const [result, setResult] = useState<ImportResult>();
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const source = event.nativeEvent as SubmitEvent;
    const preview = source.submitter?.getAttribute("value") !== "import";
    const body = new FormData(event.currentTarget);
    body.set("preview", String(preview));
    setWorking(true); setError("");
    try {
      const response = await api<ImportResult>("/console/products/import", { method: "POST", body });
      setResult(response);
      if (!preview) done();
    } catch (failure) { setError((failure as Error).message); }
    finally { setWorking(false); }
  }
  const template = "data:text/csv;charset=utf-8," + encodeURIComponent("external_id,name,category,photo_type,image_file\nSKU-100,Example shirt,tops,flat-lay,shirt.jpg\n");
  const valid = result?.rows.filter((row) => row.ok).length ?? 0;
  return <form className="stack" onSubmit={submit} onChange={() => setResult(undefined)}>
    <Notice message={error} />
    <div className="section-intro"><p>Choose a store and attach the CSV and the garment files named in its <code>image_file</code> column. Valid rows go to review.</p>
      <a className="text-action" href={template} download="product-import-template.csv"><ArrowDownToLine size={15} /> Download template</a>
    </div>
    <label>Store<select name="store_id" defaultValue="" required><option value="" disabled>Choose store</option>
      {stores.filter((store) => store.enabled).map((store) => <option value={store.id} key={store.id}>{store.name}</option>)}
    </select></label>
    <div className="form-grid">
      <label>Product CSV<input type="file" required accept=".csv,text/csv" name="csv_file" /></label>
      <label>Garment images<input type="file" required multiple accept="image/jpeg,image/png,image/webp" name="images" /></label>
    </div>
    {result && <div className="import-result">
      <strong>{valid} of {result.rows.length} rows {result.preview ? "ready" : "submitted"}</strong>
      {result.rows.some((row) => !row.ok) && <ul>{result.rows.filter((row) => !row.ok).map((row) =>
        <li key={row.row}>Row {row.row} {row.external_id && "(" + row.external_id + ")"} — {row.error}</li>
      )}</ul>}
    </div>}
    <div className="form-actions"><button className="button" value="preview" disabled={working}>{working ? "Working…" : "Preview import"}</button>
      <button className="button primary" value="import" disabled={working || !valid || !result?.preview}>Import valid rows</button>
    </div>
  </form>;
}

export default function Products({ storeId }: { storeId?: number }) {
  const admin = storeId === undefined;
  const [search, setSearch] = useState("");
  const [store, setStore] = useState("");
  const [status, setStatus] = useState("");
  const [active, setActive] = useState("");
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(1);
  const [version, refresh] = useState(0);
  const [selected, setSelected] = useState<number[]>([]);
  const [modal, setModal] = useState<"import" | "new" | Product>();
  const [message, setMessage] = useState("");
  const [actionError, setActionError] = useState("");
  const [working, setWorking] = useState(false);
  const filters = { store_id: storeId ?? store, search, status, active, category };
  const { data, error } = useData<PageData<Product>>("/console/products?" + query({ ...filters, page }), version);
  const { data: stores, error: storesError } = useData<Store[]>(admin ? "/console/stores" : null);
  const visible = data?.items ?? [];

  function change(setter: (value: string) => void, value: string) { setter(value); setPage(1); setSelected([]); }
  async function activate(ids: number[], enable: boolean) {
    setActionError(""); setMessage(""); setWorking(true);
    try {
      const result = await send<{ updated: number }>("/console/products/activate", { ids, active: enable });
      setMessage(result.updated + (result.updated === 1 ? " product " : " products ") + (enable ? "activated." : "deactivated."));
      setSelected([]); refresh((value) => value + 1);
    } catch (failure) { setActionError((failure as Error).message); }
    finally { setWorking(false); }
  }
  function submitted(text: string) { setModal(undefined); setMessage(text); setPage(1); refresh((value) => value + 1); }
  const allSelected = visible.length > 0 && visible.every((item) => selected.includes(item.id));
  const anyFilter = !!(search || store || status || active || category);

  return <>
    <Heading title={admin ? "Products" : "My products"}
      description={admin ? "Manage garment submissions and product availability across stores." : "Submit garments and follow their publication status."}
      actions={admin ? <>
        <a className="button" href={"/api/console/products/export?" + query(filters)}><ArrowDownToLine size={17} /> Export CSV</a>
        <button className="button primary" onClick={() => setModal("import")}><FileUp size={17} /> Import CSV</button>
      </> : <button className="button primary" onClick={() => setModal("new")}><Plus size={19} /> Submit product</button>}
    />
    <Notice message={error || storesError || actionError} /><Notice tone="success" message={message} />
    <section className="panel">
      <div className="filters">
        <SearchField value={search} change={(value) => change(setSearch, value)} placeholder="Search products or IDs" />
        {admin && <StoreSelect stores={stores ?? []} value={store} onChange={(value) => change(setStore, value)} />}
        <select aria-label="Review status" value={status} onChange={(event) => change(setStatus, event.target.value)}>
          <option value="">All review statuses</option><option value="pending">Pending</option><option value="published">Published</option><option value="rejected">Rejected</option>
        </select>
        <select aria-label="Active status" value={active} onChange={(event) => change(setActive, event.target.value)}>
          <option value="">Any availability</option><option value="true">Active</option><option value="false">Inactive</option>
        </select>
        <select aria-label="Category" value={category} onChange={(event) => change(setCategory, event.target.value)}>
          <option value="">All categories</option>{Object.entries(categories).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        {anyFilter && <button className="button quiet" onClick={() => { setSearch(""); setStore(""); setStatus(""); setActive(""); change(setCategory, ""); }}>
          <SlidersHorizontal size={16} /> Clear
        </button>}
      </div>
      {selected.length > 0 && <div className="bulk-actions"><strong>{selected.length} selected</strong>
        <button className="button compact" disabled={working} onClick={() => activate(selected, true)}>Activate</button>
        <button className="button compact" disabled={working} onClick={() => activate(selected, false)}>Deactivate</button>
      </div>}
      {!data && !error && <Busy />}
      {data && visible.length === 0 && <Empty title={anyFilter ? "No matching products" : "No products yet"}
        detail={anyFilter ? "Try a different search or adjust your filters." : admin ? "Products will appear here after a store submits them." : "Submit your first garment to the review queue."} />}
      {visible.length > 0 && <div className="table-scroll"><table className="data-table">
        <thead><tr>{admin && <th className="check-cell"><input type="checkbox" aria-label="Select all visible products" checked={allSelected}
          onChange={() => setSelected(allSelected ? [] : visible.map((item) => item.id))} /></th>}
          <th>Product</th>{admin && <th>Store</th>}<th>Review status</th><th>Availability</th><th>Submitted</th><th className="right">Actions</th>
        </tr></thead>
        <tbody>{visible.map((item) => <tr key={item.id}>
          {admin && <td className="check-cell"><input type="checkbox" aria-label={"Select " + item.name} checked={selected.includes(item.id)}
            onChange={() => setSelected(selected.includes(item.id) ? selected.filter((id) => id !== item.id) : [...selected, item.id])} /></td>}
          <td><div className="entity"><Thumbnail url={item.image_url} alt={item.name} />
            <div><button className="link-button cell-title" onClick={() => setModal(item)}>{item.name}</button><small>{item.external_id} · {words(item.category)}</small></div></div></td>
          {admin && <td><div className="cell-title">{item.store_name}</div><small className="url-cell">{item.store_url}</small></td>}
          <td><Badge value={item.status} />{item.is_published && item.status !== "published" && <small>Prior version published</small>}</td>
          <td><Badge value={item.active ? "active" : "inactive"} /></td><td>{dateLabel(item.created_at)}</td>
          <td className="right">{admin && item.is_published
            ? <button className="button compact" disabled={working} onClick={() => activate([item.id], !item.active)}>{item.active ? "Deactivate" : "Activate"}</button>
            : <button className="button compact" onClick={() => setModal(item)}>Details</button>}</td>
        </tr>)}</tbody>
      </table></div>}
      {data && data.total > 0 && <Pagination data={data} onPage={(value) => { setPage(value); setSelected([]); }} />}
    </section>
    {modal === "import" && <Modal title="Import products" onClose={() => setModal(undefined)} wide>
      <ImportForm stores={stores ?? []} done={() => { refresh((value) => value + 1); setPage(1); }} />
    </Modal>}
    {modal === "new" && storeId !== undefined && <Modal title="Submit a product" onClose={() => setModal(undefined)}>
      <ProductForm storeId={storeId} done={submitted} close={() => setModal(undefined)} />
    </Modal>}
    {typeof modal === "object" && <Modal title={modal.name} onClose={() => setModal(undefined)}>
      <div className="detail-grid"><Thumbnail url={modal.image_url} alt={modal.name} large />
        <div className="stack small-gap">
          <Badge value={modal.status} /><div><strong>Store product ID</strong><p>{modal.external_id}</p></div>
          <div><strong>Garment</strong><p>{words(modal.category)} · {words(modal.photo_type)}</p></div>
          {modal.reject_note && <Notice message={modal.reject_note} />}
        </div>
      </div>
      {storeId !== undefined && modal.status !== "pending" && <div className="section-spaced">
        <h3>Submit an updated version</h3><ProductForm storeId={storeId} product={modal} done={submitted} close={() => setModal(undefined)} />
      </div>}
    </Modal>}
  </>;
}
