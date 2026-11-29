import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle, Copy, Globe, Info, Prohibit } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PageHeader, Panel } from "@/components/crm/PageBits";
import { ENTITIES } from "@/config/entities";
import { useQuickAdd } from "@/context/QuickAddContext";
import { api, errorMessage } from "@/lib/api";
import { useInvalidate } from "@/lib/meta";
import { fmtDate } from "@/lib/format";
import { toast } from "sonner";

function Found({ label, values, testId }) {
  const list = (Array.isArray(values) ? values : [values]).filter(Boolean);
  return (
    <div className="grid grid-cols-[140px_1fr] gap-3 py-2 border-b last:border-0 text-sm" data-testid={testId}>
      <div className="label-caps pt-0.5">{label}</div>
      <div className="min-w-0 space-y-1">
        {list.length === 0 ? <span className="text-muted-foreground italic">Not found — leave blank</span> : list.map((v) => (
          <div key={v} className="flex items-start gap-2 group">
            <span className="break-words min-w-0">{v}</span>
            <button onClick={() => { navigator.clipboard?.writeText(v); toast.success("Copied"); }} className="opacity-50 group-hover:opacity-100 shrink-0" aria-label="Copy"><Copy className="h-3.5 w-3.5" /></button>
          </div>
        ))}
      </div>
    </div>
  );
}

export function ResultView({ log }) {
  const { openForm } = useQuickAdd();
  const navigate = useNavigate();
  const invalidate = useInvalidate();
  const ex = log.extracted;
  const save = (entityKey) => openForm({
    entityKey,
    defaults: {
      name: ex.name || null, website: ex.website || null, phone: ex.org_phone || null, email: ex.org_email || null,
      address: ex.address || null, city: ex.city || null, state: ex.state || null, source_urls: [log.final_url || log.url],
    },
    onSaved: async (doc) => {
      await api.post(`/research/logs/${log.id}/link`, { saved_entity: entityKey, saved_id: doc.id }).catch(() => {});
      invalidate();
      navigate(`${ENTITIES[entityKey].path}/${doc.id}`);
    },
  });

  return (
    <Panel title="Fetch result" testId="research-result">
      <div className="flex flex-wrap items-center gap-3 text-sm mb-4">
        {log.robots_allowed === false ? (
          <span className="inline-flex items-center gap-1.5 text-rose-600" data-testid="research-robots-status"><Prohibit className="h-4 w-4" /> {log.robots_note}</span>
        ) : log.robots_allowed ? (
          <span className="inline-flex items-center gap-1.5 text-emerald-600" data-testid="research-robots-status"><CheckCircle className="h-4 w-4" /> {log.robots_note}</span>
        ) : null}
        <span className="text-muted-foreground font-mono text-xs">Fetched {fmtDate(log.fetched_at)} · {log.final_url || log.url}</span>
      </div>
      {!ex ? (
        <p className="text-sm" data-testid="research-no-data">
          {log.status === "blocked_by_robots" ? "This site asks automated tools not to fetch this page, so nothing was collected." : `Could not read this page (${log.status}${log.error ? `: ${log.error}` : ""}).`}
        </p>
      ) : (<>
        <p className="text-xs text-muted-foreground mb-2">Review everything below. Only structured business details (name, phone, email, address) are pre-filled — check them before saving. Nothing is saved until you click a save button.</p>
        <div className="rounded-md border px-3">
          <Found label="Business name" values={ex.name} testId="research-found-name" />
          <Found label="Page title" values={ex.page_title} />
          <Found label="Description" values={ex.description} />
          <Found label="Website" values={ex.website} />
          <Found label="Emails on page" values={ex.emails} testId="research-found-emails" />
          <Found label="Phones on page" values={ex.phones} testId="research-found-phones" />
          <Found label="Address" values={[ex.address, ex.city, ex.state].filter(Boolean).join(", ")} />
          <Found label="Social links" values={Object.values(ex.social_links || {})} />
          <Found label="Headings" values={ex.headings} />
        </div>
        <details className="mt-3 text-sm"><summary className="cursor-pointer text-muted-foreground">Page text excerpt</summary><p className="mt-2 text-xs whitespace-pre-wrap text-muted-foreground">{ex.text_excerpt}</p></details>
        <div className="flex flex-wrap gap-2 mt-4">
          <Button size="sm" onClick={() => save("companies")} data-testid="research-save-company">Review & save as Business</Button>
          <Button size="sm" variant="outline" onClick={() => save("partners")} data-testid="research-save-partner">Review & save as Referral Partner</Button>
        </div>
      </>)}
    </Panel>
  );
}

export default function Research() {
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [log, setLog] = useState(null);
  const invalidate = useInvalidate();

  const fetchPage = async (e) => {
    e.preventDefault();
    setBusy(true);
    setLog(null);
    try {
      const { data } = await api.post("/research/fetch", { url });
      setLog(data);
      invalidate();
    } catch (err) { toast.error(errorMessage(err)); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Research" title="Website Research" description="Pull basic public details from a single web page you already know about." />
      <div className="rounded-md border-l-4 border-blue-500 bg-blue-500/10 p-4 text-sm flex gap-3" data-testid="research-capabilities-note">
        <Info className="h-5 w-5 text-blue-600 shrink-0" />
        <div className="space-y-1">
          <p className="font-semibold">What this tool can and can't do</p>
          <ul className="list-disc ml-4 text-muted-foreground space-y-0.5">
            <li>It fetches <strong>one public page</strong> at the URL you enter. It is <strong>not a search engine</strong> and cannot discover businesses for you.</li>
            <li>It checks the site's robots.txt first and stops if fetching is disallowed.</li>
            <li>It records the source URL and time of every fetch in the Research Library.</li>
            <li>It shows what it found for your review. Unknown details stay blank. Nothing is saved automatically.</li>
          </ul>
        </div>
      </div>
      <form onSubmit={fetchPage} className="flex flex-col sm:flex-row gap-2 max-w-2xl">
        <div className="relative flex-1">
          <Globe className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input className="pl-9" placeholder="e.g. examplewelding.com/contact" value={url} onChange={(e) => setUrl(e.target.value)} required data-testid="research-url-input" />
        </div>
        <Button type="submit" disabled={busy} data-testid="research-fetch-button">{busy ? "Fetching…" : "Fetch page"}</Button>
      </form>
      {log && <ResultView log={log} />}
    </div>
  );
}
