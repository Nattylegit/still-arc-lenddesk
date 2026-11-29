import { PageHeader, Panel } from "@/components/crm/PageBits";

const PAGES = {
  outreach: {
    title: "Outreach Studio",
    description: "Personalized partner and borrower outreach drafts.",
    points: [
      "Drafts will be generated only from records and research you've reviewed and saved.",
      "Relationship-building guidance will reference only verified public material you approve, such as Oz Konar's published work. LendDesk does not invent his teachings or imply any affiliation.",
      "Drafts will never be sent automatically — you copy, edit and send them yourself.",
      "The AI model has not been chosen yet. This will be set up in a later milestone.",
    ],
  },
  lenders: {
    title: "Lenders",
    description: "A directory of lenders and brokers you submit to.",
    points: ["For now, record the lender or broker on each Funding Opportunity (\"Lender / broker submitted to\").", "A full directory with product boxes, contacts and submission history is planned."],
  },
  reports: {
    title: "Reports",
    description: "Partner performance, conversion and commission reports.",
    points: ["The Dashboard and Commissions pages already summarize your pipeline.", "Use Settings → Export for CSV/JSON to analyze in a spreadsheet in the meantime."],
  },
};

export default function ComingSoon({ page }) {
  const p = PAGES[page];
  return (
    <div>
      <PageHeader eyebrow="Not built yet" title={p.title} description={p.description} testId={`coming-soon-${page}`} />
      <Panel title={<span className="flex items-center gap-2">Coming soon <span className="text-[10px] border border-dashed rounded px-1.5 py-0.5 font-sans">Unfinished feature</span></span>}>
        <ul className="list-disc ml-5 space-y-1.5 text-sm text-muted-foreground">{p.points.map((t) => <li key={t}>{t}</li>)}</ul>
      </Panel>
    </div>
  );
}
