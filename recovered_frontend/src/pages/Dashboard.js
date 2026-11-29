import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Plus, WarningCircle } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader, Panel } from "@/components/crm/PageBits";
import { StatusBadge } from "@/components/crm/StatusBadge";
import { ENTITIES } from "@/config/entities";
import { useAuth } from "@/context/AuthContext";
import { useQuickAdd } from "@/context/QuickAddContext";
import { api } from "@/lib/api";
import { useMeta } from "@/lib/meta";
import { compactMoney, fmtDate, localToday, money } from "@/lib/format";

function Kpi({ label, value, sub, tone, testId, to }) {
  const body = (
    <div className={`rounded-md border bg-card p-4 h-full transition-colors duration-200 hover:border-foreground/30 ${tone === "rose" ? "border-rose-500/60 bg-rose-500/5" : ""}`}>
      <div className="label-caps">{label}</div>
      <div className={`font-mono text-2xl tracking-tighter mt-2 ${tone === "rose" ? "text-rose-600 dark:text-rose-400" : tone === "emerald" ? "text-emerald-600 dark:text-emerald-400" : ""}`} data-testid={testId}>{value}</div>
      {sub && <div className="text-xs text-muted-foreground mt-1">{sub}</div>}
    </div>
  );
  return to ? <Link to={to}>{body}</Link> : body;
}

function FollowItem({ f }) {
  const path = f.entity_type ? `${ENTITIES[f.entity_type].path}/${f.entity_id}` : "/followups";
  return (
    <Link to={path} className="flex items-center justify-between gap-3 px-3 py-2 rounded-md hover:bg-accent even:bg-muted/40" data-testid={`dash-followup-${f.id}`}>
      <div className="min-w-0">
        <div className="text-sm font-medium truncate">{f.title}</div>
        <div className="text-xs text-muted-foreground truncate">{f.entity_name || "Task"}{f.entity_type ? ` · ${ENTITIES[f.entity_type].singular}` : ""}</div>
      </div>
      <span className={`font-mono text-xs shrink-0 ${f.bucket === "overdue" ? "text-rose-600 dark:text-rose-400 font-semibold" : "text-amber-700 dark:text-amber-400"}`}>{fmtDate(f.due)}</span>
    </Link>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const { openForm } = useQuickAdd();
  const { label } = useMeta();
  const { data: d } = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get("/dashboard", { params: { today: localToday() } }).then((r) => r.data) });
  const first = (user?.name || "").split(" ")[0] || "there";

  const actions = (<>
    <Button size="sm" onClick={() => openForm({ entityKey: "partners" })} data-testid="dash-add-partner" className="gap-1"><Plus className="h-4 w-4" weight="bold" />Referral Partner</Button>
    <Button size="sm" variant="outline" onClick={() => openForm({ entityKey: "companies" })} data-testid="dash-add-company" className="gap-1"><Plus className="h-4 w-4" />Business</Button>
    <Button size="sm" variant="outline" onClick={() => openForm({ entityKey: "opportunities" })} data-testid="dash-add-opportunity" className="gap-1"><Plus className="h-4 w-4" />Funding Opportunity</Button>
  </>);

  if (!d) return (<><PageHeader title={`Welcome back, ${first}`} actions={actions} /><div className="grid grid-cols-2 lg:grid-cols-6 gap-3">{[...Array(6)].map((_, i) => <Skeleton key={i} className="h-24" />)}</div></>);
  const overdue = d.followups.overdue;
  const maxStage = Math.max(1, ...Object.values(d.opportunities.by_stage).map((s) => s.count));

  return (
    <div className="space-y-6">
      <PageHeader eyebrow={fmtDate(d.today)} title={`Welcome back, ${first}`} description="Today's relationships, follow-ups and funding at a glance." actions={actions} />
      {overdue.length > 0 && (
        <Link to="/followups" className="flex items-center gap-2 rounded-md border-l-4 border-rose-500 bg-rose-500/10 px-4 py-3 text-sm text-rose-700 dark:text-rose-300 fade-up" data-testid="dash-overdue-banner">
          <WarningCircle className="h-5 w-5" weight="fill" /> You have {overdue.length} overdue follow-up{overdue.length > 1 ? "s" : ""}. Review them now →
        </Link>
      )}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3 fade-up">
        <Kpi label="Overdue" value={overdue.length} sub={`${d.followups.today.length} due today`} tone={overdue.length ? "rose" : ""} testId="kpi-overdue" to="/followups" />
        <Kpi label="Active partners" value={d.partners.active} sub={`${d.partners.total} referral partners`} testId="kpi-active-partners" to="/partners" />
        <Kpi label="Businesses" value={d.companies.total} sub={`${d.companies.by_segment.trades || 0} trades · ${d.companies.by_segment.general || 0} general`} testId="kpi-businesses" to="/companies" />
        <Kpi label="Open pipeline" value={compactMoney(d.opportunities.open_amount)} sub={`${d.opportunities.open} open opportunities`} testId="kpi-open-pipeline" to="/pipeline" />
        <Kpi label="Expected comm." value={compactMoney(d.commissions.expected_open + d.commissions.expected_funded_unpaid)} sub={`${money(d.commissions.expected_funded_unpaid)} funded, unpaid`} testId="kpi-expected-commission" to="/commissions" />
        <Kpi label="Received comm." value={compactMoney(d.commissions.received)} sub="Confirmed paid" tone="emerald" testId="kpi-received-commission" to="/commissions" />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Panel title="Needs attention" className="lg:col-span-2" testId="dash-followups-panel" action={<Link to="/followups" className="text-xs underline">All follow-ups</Link>}>
          {overdue.length + d.followups.today.length === 0 ? <p className="text-sm text-muted-foreground">Nothing overdue or due today. Nice.</p> : (
            <div className="-mx-2 space-y-0.5">
              {overdue.length > 0 && <div className="label-caps px-3 pt-1 !text-rose-600">Overdue</div>}
              {overdue.slice(0, 8).map((f) => <FollowItem key={f.id} f={f} />)}
              {d.followups.today.length > 0 && <div className="label-caps px-3 pt-3">Due today</div>}
              {d.followups.today.slice(0, 6).map((f) => <FollowItem key={f.id} f={f} />)}
            </div>
          )}
          {d.followups.this_week.length > 0 && <p className="text-xs text-muted-foreground mt-3">{d.followups.this_week.length} more due in the next 7 days.</p>}
        </Panel>
        <Panel title="Pipeline by stage" testId="dash-pipeline-panel" action={<Link to="/pipeline" className="text-xs underline">Board</Link>}>
          <div className="space-y-2">
            {Object.entries(d.opportunities.by_stage).map(([stage, s]) => (
              <div key={stage} className="text-sm" data-testid={`dash-stage-${stage}`}>
                <div className="flex justify-between text-xs mb-0.5"><span>{label("deal_stages", stage)}</span><span className="font-mono">{s.count} · {compactMoney(s.amount)}</span></div>
                <div className="h-1.5 rounded-sm bg-muted"><div className={`h-full rounded-sm ${stage === "funded" ? "bg-emerald-500" : ["declined", "withdrawn"].includes(stage) ? "bg-slate-400" : "bg-amber-500"}`} style={{ width: `${(s.count / maxStage) * 100}%` }} /></div>
              </div>
            ))}
          </div>
        </Panel>
        <Panel title="Partner relationships" testId="dash-partner-panel">
          {d.partners.total === 0 ? <p className="text-sm text-muted-foreground">No referral partners yet.</p> : (
            <div className="flex flex-wrap gap-2">
              {Object.entries(d.partners.by_status).map(([s, n]) => (
                <Link key={s} to={`/partners?relationship_status=${s}`}><StatusBadge metaKey="relationship_statuses" value={s} text={`${label("relationship_statuses", s)} · ${n}`} /></Link>
              ))}
            </div>
          )}
          <div className="grid grid-cols-2 gap-2 mt-4 text-sm">
            <Link to="/opportunities?segment=trades" className="rounded-md border p-3 hover:bg-accent"><div className="label-caps">Trades open</div><div className="font-mono text-xl">{d.opportunities.open_by_segment.trades || 0}</div></Link>
            <Link to="/opportunities?segment=general" className="rounded-md border p-3 hover:bg-accent"><div className="label-caps">General open</div><div className="font-mono text-xl">{d.opportunities.open_by_segment.general || 0}</div></Link>
          </div>
        </Panel>
        <Panel title="Recent activity" className="lg:col-span-2" testId="dash-activity-panel">
          {d.recent_activity.length === 0 ? <p className="text-sm text-muted-foreground">Log calls, emails and meetings on any record to build contact history.</p> : (
            <ul className="space-y-2">
              {d.recent_activity.map((a) => (
                <li key={a.id} className="text-sm flex gap-3">
                  <span className="font-mono text-xs text-muted-foreground w-24 shrink-0 pt-0.5">{fmtDate(a.occurred_at)}</span>
                  <span className="min-w-0"><Link to={`${ENTITIES[a.entity_type].path}/${a.entity_id}`} className="font-medium hover:underline">{a.entity_name}</Link> <span className="text-muted-foreground">· {label("activity_kinds", a.kind)} —</span> <span className="break-words">{a.summary}</span></span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}
