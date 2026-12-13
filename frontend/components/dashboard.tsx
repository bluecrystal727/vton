"use client";

import { ArrowRight, Boxes, CalendarClock, CheckCircle2, ClipboardCheck, Store } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { dateLabel, useData, type DashboardData } from "./api";
import { Busy, Empty, Heading, Notice } from "./ui";

export default function Dashboard() {
  const [days, setDays] = useState("30");
  const { data, error } = useData<DashboardData>("/console/dashboard?days=" + days);
  const stats = [
    { title: "Total products", count: data?.products, detail: "Across all stores", icon: Boxes, style: "blue", href: "/admin/products" },
    { title: "Active products", count: data?.active_products, detail: "Published and active", icon: CheckCircle2, style: "green", href: "/admin/products" },
    { title: "Stores", count: data?.stores, detail: "Registered stores", icon: Store, style: "violet", href: "/admin/stores" },
    { title: "Pending review", count: data?.pending, detail: "Product submissions", icon: ClipboardCheck, style: "amber", href: "/review" },
  ];
  const maxProducts = Math.max(1, ...(data?.by_store.map((item) => item.active_products) ?? []));
  return <>
    <Heading title="Dashboard" description="Monitor your stores, product catalog, and paid access." />
    <Notice message={error} />
    <div className="stats-grid">
      {stats.map(({ title, count, detail, icon: Icon, style, href }) => <Link className="stat-card panel" href={href} key={title}>
        <div className="stat-top"><span className={"metric-icon " + style}><Icon size={21} strokeWidth={1.8} /></span><ArrowRight size={17} className="stat-arrow" /></div>
        <div className="metric-title">{title}</div>
        <strong className="metric-number">{count?.toLocaleString() ?? "—"}</strong>
        <span className="metric-detail">{detail}</span>
      </Link>)}
    </div>
    <div className="dashboard-grid">
      <section className="panel">
        <div className="panel-heading"><div><h2>Activity by store</h2><p>Active products and distinct try-on shoppers</p></div>
          <select value={days} onChange={(e) => setDays(e.target.value)} aria-label="Shopper activity date range">
            <option value="7">Last 7 days</option><option value="30">Last 30 days</option>
            <option value="90">Last 90 days</option><option value="0">All time</option>
          </select>
        </div>
        {!data && !error && <Busy />}
        {data?.by_store.length ? <div className="table-scroll"><table className="data-table">
          <thead><tr><th>Store</th><th>Active products</th><th className="right">Shoppers</th></tr></thead>
          <tbody>{data.by_store.map((item) => <tr key={item.id}>
            <td><span className="cell-title">{item.name}</span></td>
            <td><div className="bar-cell"><div className="bar-track"><i style={{ width: item.active_products / maxProducts * 100 + "%" }} /></div><strong>{item.active_products}</strong></div></td>
            <td className="right">{item.shoppers.toLocaleString()}</td>
          </tr>)}</tbody>
        </table></div> : data && <Empty title="No stores yet" detail="Create a store to track its products and shopper activity." />}
      </section>
      <section className="panel">
        <div className="panel-heading"><div><h2>Expiring access</h2><p>Paid access ending in the next 72 hours</p></div><span className="metric-icon amber"><CalendarClock size={20} /></span></div>
        {!data && !error && <Busy />}
        {data?.expiring.length ? <ul className="expiry-list">{data.expiring.map((store) => <li key={store.id}>
          <div><strong>{store.name}</strong><span>Ends {dateLabel(store.ends_at, true)}</span></div>
          <span className="expiry-hours">{Math.max(0, Math.ceil((new Date(store.ends_at).getTime() - Date.now()) / 3_600_000))}h left</span>
        </li>)}</ul> : data && <Empty title="No upcoming expirations" />}
        <div className="panel-footer"><Link className="text-action" href="/admin/stores">Manage stores <ArrowRight size={15} /></Link></div>
      </section>
    </div>
  </>;
}
