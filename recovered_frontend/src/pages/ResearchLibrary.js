import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Trash } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PageHeader, EmptyState } from "@/components/crm/PageBits";
import { StatusBadge } from "@/components/crm/StatusBadge";
import { ExportMenu } from "@/components/crm/ExportMenu";
import { ResultView } from "@/pages/Research";
import { ENTITIES } from "@/config/entities";
import { api, errorMessage } from "@/lib/api";
import { useInvalidate } from "@/lib/meta";
import { fmtDate } from "@/lib/format";
import { toast } from "sonner";

export default function ResearchLibrary() {
  const invalidate = useInvalidate();
  const [viewing, setViewing] = useState(null);
  const { data = [] } = useQuery({ queryKey: ["research_logs"], queryFn: () => api.get("/research/logs").then((r) => r.data) });
  const remove = async (id) => {
    await api.delete(`/research/logs/${id}`).catch((e) => toast.error(errorMessage(e)));
    invalidate();
  };

  return (
    <div>
      <PageHeader eyebrow="Research" title="Research Library" description="Every page you've fetched, with its source URL, robots.txt result and what was saved." actions={<ExportMenu name="research_logs" />} />
      {data.length === 0 ? <EmptyState title="No research yet" testId="library-empty"><Link to="/research" className="underline">Fetch a public page</Link> to start.</EmptyState> : (
        <div className="rounded-md border bg-card overflow-x-auto">
          <Table data-testid="library-table">
            <TableHeader><TableRow>{["Source URL", "Fetched", "robots.txt", "Result", "Saved as", ""].map((h) => <TableHead key={h} className="label-caps h-9">{h}</TableHead>)}</TableRow></TableHeader>
            <TableBody>
              {data.map((l) => (
                <TableRow key={l.id} className="even:bg-muted/40" data-testid={`library-row-${l.id}`}>
                  <TableCell className="py-2 px-3 max-w-[320px]"><a href={l.final_url || l.url} target="_blank" rel="noreferrer" className="text-sm hover:underline break-all">{l.final_url || l.url}</a></TableCell>
                  <TableCell className="py-2 px-3 font-mono text-xs">{fmtDate(l.fetched_at)}</TableCell>
                  <TableCell className="py-2 px-3"><StatusBadge value={l.robots_allowed ? "done" : "declined"} text={l.robots_allowed ? "Allowed" : l.robots_allowed === false ? "Disallowed" : "Unknown"} /></TableCell>
                  <TableCell className="py-2 px-3 text-sm">{l.status}</TableCell>
                  <TableCell className="py-2 px-3 text-sm">{l.saved_id ? <Link className="hover:underline" to={`${ENTITIES[l.saved_entity].path}/${l.saved_id}`}>{ENTITIES[l.saved_entity].singular}</Link> : "—"}</TableCell>
                  <TableCell className="py-2 px-3 text-right whitespace-nowrap">
                    <Button size="sm" variant="outline" onClick={() => setViewing(l)} data-testid={`library-view-${l.id}`}>Review</Button>
                    <Button size="icon" variant="ghost" onClick={() => remove(l.id)} aria-label="Delete" data-testid={`library-delete-${l.id}`}><Trash className="h-4 w-4" /></Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      <Dialog open={!!viewing} onOpenChange={(o) => !o && setViewing(null)}>
        <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle className="font-heading">Research review</DialogTitle></DialogHeader>
          {viewing && <ResultView log={viewing} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
