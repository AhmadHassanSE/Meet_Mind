import { useState } from 'react';
import { Lock, Sparkles } from 'lucide-react';
import { api } from './api';

export type SummaryData = {
  overview: string | null; points: { text: string; source_ids: number[] }[];
  dropped: { text: string; source_ids: number[]; reason: string }[]; warnings: string[];
  model: string; generated_at: string; turns: number;
};
type Item = { id?: string; task: string; owner?: string | null; deadline?: string | null; review_status?: string; kind?: string };

const warningText: Record<string, string> = {
  overview_removed_unsupported_detail: 'The overview mentioned a detail that is not in the key points, so it was removed.',
  summarised_from_machine_translation: 'Summarised from a machine translation of the Urdu transcript. Check it against the original.',
  some_points_dropped: 'Some points the model suggested did not match the transcript and were left out.',
};

/** AI summary whose points each link back to the transcript; action items come from the reviewed list, not the model. */
export function MeetingSummary({ meetingId, summary, items, canOrganize, onChanged, onShowSource, onOpenItems }: {
  meetingId: string; summary?: SummaryData | null; items: Item[]; canOrganize: boolean;
  onChanged: () => void; onShowSource: (ids: number[]) => void; onOpenItems: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function generate() {
    setBusy(true); setError('');
    try { await api(`/meetings/${meetingId}/summary`, 'POST'); onChanged(); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  const approved = items.filter(i => i.review_status === 'approved' && i.kind !== 'cancellation');
  const pending = items.filter(i => !i.review_status || i.review_status === 'pending').length;
  return <section className="panel meeting-summary" aria-labelledby="summary-title">
    <div className="panel-head"><h2 id="summary-title">Summary</h2>
      {canOrganize && <button className={summary ? '' : 'primary'} disabled={busy} onClick={() => void generate()}>
        <Sparkles size={16} aria-hidden="true"/>{busy ? 'Summarising locally…' : summary ? 'Summarise again' : 'Summarise meeting'}</button>}</div>
    {error && <p role="alert" className="error">{error}</p>}
    {busy && <div className="scanning" aria-hidden="true"><span/></div>}
    {!summary ? <p className="muted">{canOrganize ? 'Create a short summary of what was discussed. Every point links to the part of the transcript it comes from.'
      : 'No summary yet. The organizer can create one.'}</p> : <>
      {summary.overview && <p className="summary-overview">{summary.overview}</p>}
      <h3>Key points</h3>
      <ul className="summary-points">{summary.points.map((p, i) => <li key={i}><span>{p.text}</span>
        <button className="link-button" onClick={() => onShowSource(p.source_ids)} aria-label={`Show transcript for: ${p.text}`}>
          {p.source_ids.length === 1 ? 'Show in transcript' : `Show ${p.source_ids.length} lines`}</button></li>)}</ul>
      {summary.warnings.filter(w => warningText[w]).map(w => <p key={w} className="muted small">{warningText[w]}</p>)}
      <small className="muted">AI-generated {new Date(summary.generated_at).toLocaleString()} by {summary.model} on this computer. It can overstate what was agreed, so check important points against the transcript.</small>
    </>}
    <h3>Agreed action items</h3>
    {approved.length ? <ul className="summary-points">{approved.map((i, n) => <li key={i.id || n}><span>{i.task}{i.owner ? ` — ${i.owner}` : ''}{i.deadline ? `, ${i.deadline}` : ''}</span></li>)}</ul>
      : <p className="muted">None approved yet.</p>}
    {pending > 0 && <button className="link-button" onClick={onOpenItems}>{pending} item{pending === 1 ? '' : 's'} still to review</button>}
  </section>;
}

/** Organizers mark a meeting confidential; admins then need a recorded reason to open it. */
export function ConfidentialSetting({ meetingId, confidential, canOrganize, onChanged }: {
  meetingId: string; confidential: boolean; canOrganize: boolean; onChanged: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function toggle(value: boolean) {
    setBusy(true); setError('');
    try { await api(`/meetings/${meetingId}/confidential`, 'PATCH', { confidential: value }); onChanged(); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  if (!canOrganize && !confidential) return null;
  return <section className="panel confidential-setting"><h2><Lock size={18} aria-hidden="true"/> Confidential</h2>
    {canOrganize ? <label className="check"><input type="checkbox" checked={confidential} disabled={busy} onChange={e => void toggle(e.target.checked)}/>
      Keep this meeting private to the people in it</label> : <p>This meeting is confidential.</p>}
    <p className="muted small">Admins cannot open a confidential meeting unless they record a reason. Their access lasts one hour and is written to the audit log.</p>
    {error && <p role="alert" className="error">{error}</p>}
  </section>;
}
