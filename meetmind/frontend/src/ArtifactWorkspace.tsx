import React, { useEffect, useRef, useState } from 'react';
import { Mail, Ticket } from 'lucide-react';
import type { Commitment } from './CommitmentResults';
import { api } from './api';

type Draft = { id: string; meeting_id: string; meeting_title: string; status: string; revision: number; channel: 'email' | 'jira';
  jira?: { project_key: string; site: string; assignee_name: string | null; assignee_account_id: string | null };
  to: string[]; subject: string; body: string; model: string; approval_valid: boolean; source_current: boolean;
  source: { task: string; owner: string | null; deadline: string | null; evidence: { quote: string }[] };
  policy: { can_approve: boolean; violations: string[]; approvals_required: number };
  partial_approvals?: { by: string; label: string; at: string }[];
  draft_warnings?: string[];
  approval: { approved_by_label?: string; admin_override?: boolean } | null;
  delivery?: { status: string; detail?: string; sender?: string; message_id?: string; url?: string } | null;
  rights: { can_edit: boolean; can_decide: boolean; can_override: boolean; can_organize: boolean; assignee_id: string | null };
  escalation?: { at: string; waiting_since: string; hours: number; owner_id: string } | null;
  history: { at: string; action: string; note: string; revision: number; actor?: string; admin_override?: boolean }[] };
export type DraftSource = { meeting_id: string; commitment: Commitment };
const labels: Record<string,string> = {drafting:'Generating', draft:'Needs approval', approved:'Approved',
  rejected:'Rejected', source_changed:'Source changed', failed:'Generation failed'};

/** Colour family for a draft's state: waiting, approved/sent, failed/rejected, or neutral. */
function tone(d: Pick<Draft,'status'|'approval_valid'|'delivery'>) {
  if (d.delivery?.status==='failed' || d.status==='failed' || d.status==='rejected' || d.status==='source_changed') return 'bad';
  if (d.delivery?.status==='sent' || (d.status==='approved' && d.approval_valid)) return 'ok';
  if (d.status==='draft' || d.status==='drafting' || d.status==='approved') return 'wait';
  return 'neutral';
}

export function ArtifactWorkspace({source, onMeeting, queue=false}: {source: DraftSource | null; onMeeting:(id:string)=>void; queue?: boolean}) {
  const [drafts,setDrafts]=useState<Draft[]>([]), [draft,setDraft]=useState<Draft | null>(null);
  const [recipients,setRecipients]=useState(''), [to,setTo]=useState(''), [subject,setSubject]=useState(''), [body,setBody]=useState('');
  const [note,setNote]=useState(''), [channel,setChannel]=useState<'email' | 'jira'>('email');
  const [busy,setBusy]=useState(false), [error,setError]=useState('');
  const requestKey=useRef(crypto.randomUUID());
  const refresh=()=>api<Draft[]>(queue ? '/artifacts?awaiting_me=true' : '/artifacts').then(list=>{
    setDrafts(list);setDraft(current=>current ? list.find(item=>item.id===current.id) || current : null);
  });
  useEffect(()=>{setDraft(null);void refresh().catch(e=>setError(e.message));},[queue]);
  // A linked owner account suggests the recipient; the user still confirms it.
  useEffect(()=>{setRecipients(source?.commitment.assignee?.email || '');setDraft(null);setError('');requestKey.current=crypto.randomUUID();},[source]);
  useEffect(()=>{if(draft){setTo(draft.to.join(', '));setSubject(draft.subject);setBody(draft.body);setNote('');}},[draft?.id,draft?.revision]);
  useEffect(()=>{
    if(draft?.status!=='drafting') return;
    let disposed=false;
    const timer=setInterval(()=>{void api<Draft>(`/artifacts/${draft.id}`).then(value=>{
      if(!disposed)setDraft(value);
    }).catch(e=>{if(!disposed)setError(e.message);});},1500);
    return ()=>{disposed=true;clearInterval(timer);};
  },[draft?.id,draft?.status]);
  async function create() {
    if(!source?.commitment.id || busy)return;
    setBusy(true);setError('');
    try {
      const result=await api<Draft>(`/meetings/${source.meeting_id}/artifacts`,'POST',{
        commitment_id:source.commitment.id,commitment_revision:source.commitment.revision || 0,channel,
        to:channel==='email' ? recipients.split(',').map(v=>v.trim()).filter(Boolean) : [],idempotency_key:requestKey.current});
      setDraft(result);await refresh();requestKey.current=crypto.randomUUID();
    } catch(e) {
      setError((e as Error).message);
      if((e as {status?:number}).status)requestKey.current=crypto.randomUUID();
      void refresh().catch(()=>{});
    } finally {setBusy(false);}
  }
  async function save(decision?: 'approved' | 'rejected') {
    if(!draft || busy)return;
    setBusy(true);setError('');
    try {
      const updated=decision
        ? await api<Draft>(`/artifacts/${draft.id}/review`,'POST',{revision:draft.revision,decision,note})
        : await api<Draft>(`/artifacts/${draft.id}`,'PATCH',{revision:draft.revision,
            to:to.split(',').map(v=>v.trim()).filter(Boolean),subject,body});
      setDraft(updated);await refresh();
    } catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  async function send() {
    if(!draft || busy)return;
    setBusy(true);setError('');
    try {setDraft(await api<Draft>(`/artifacts/${draft.id}/send`,'POST'));await refresh();}
    catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  const dirty=Boolean(draft && (to!==draft.to.join(', ') || subject!==draft.subject || body!==draft.body));
  const open=Boolean(draft && ['draft','approved','rejected'].includes(draft.status));
  const editable=open && Boolean(draft?.rights.can_edit);
  // A second, different person (organizer or owner) completes a two-person approval.
  const partial=draft?.partial_approvals || [];
  const second=Boolean(draft && partial.length && draft.policy.approvals_required>1 && draft.rights.can_organize);
  const override=Boolean(draft && !draft.rights.can_decide && !second && draft.rights.can_override);
  const decidable=open && Boolean(draft && (draft.rights.can_decide || second || override));
  return <><div className="page-head"><div><h1>{queue ? 'My approvals' : 'All follow-ups'}</h1>
    <p className="muted">{queue ? 'Emails and tickets for your action items. Read each one, then approve it to send, or reject it.'
      : 'Every follow-up email and Jira ticket. Nothing is sent until the owner of the action item approves it.'}</p></div></div>
    {error && <p role="alert" className="error">{error}</p>}
    {source && !queue && <form className="panel form" onSubmit={e=>{e.preventDefault();void create();}}>
      <h2>Create follow-up</h2><p dir="auto">{source.commitment.task}</p>
      <div className="review-controls" role="radiogroup" aria-label="Follow-up channel">{(['email','jira'] as const).map(value=><label className="check" key={value}><input type="radio" name="channel" checked={channel===value} onChange={()=>{setChannel(value);requestKey.current=crypto.randomUUID();}}/> {value==='email' ? 'Email' : 'Jira ticket'}</label>)}</div>
      {channel==='jira' ? <small className="muted">The ticket is assigned to the linked owner's Jira account{source.commitment.assignee ? ` (${source.commitment.assignee.name})` : ' (no owner linked: unassigned)'}. An admin connects Jira under Admin → Jira.</small> : <>
      <label>Recipient email addresses<input required value={recipients} onChange={e=>{setRecipients(e.target.value);requestKey.current=crypto.randomUUID();}} placeholder="person@example.com, colleague@example.com" disabled={busy}/></label>
      <small className="muted">{source.commitment.assignee ? `Suggested from the linked owner account (${source.commitment.assignee.name}). Confirm before generating.` : 'Enter recipients explicitly; an owner\'s name is not an email address.'}</small></>}
      <button className="primary" disabled={busy || (channel==='email' && !recipients.trim())}>{busy ? 'Generating locally…' : channel==='jira' ? 'Generate ticket draft' : 'Generate email draft'}</button>
    </form>}
    {!source && !draft && !queue && <p className="muted">To create one, open a meeting and finish reviewing its action items.</p>}
    <div className="artifact-layout"><section className="panel artifact-list"><div className="row"><h2>{queue ? 'Waiting for you' : 'Follow-ups'}</h2><button onClick={()=>void refresh().catch(e=>setError(e.message))}>Refresh</button></div>
      {!drafts.length && <p className="muted">{queue ? 'Nothing is waiting for your approval.' : 'No drafts yet.'}</p>}
      {drafts.map((item,index)=><button className={`artifact-entry spot tone-${tone(item)}${draft?.id===item.id ? ' selected' : ''}`} style={{'--i':Math.min(index,10)} as React.CSSProperties} key={item.id} aria-current={draft?.id===item.id ? 'true' : undefined} onClick={()=>{setDraft(item);setError('');}}>
        <span className="entry-icon" aria-hidden="true">{item.channel==='jira' ? <Ticket size={16}/> : <Mail size={16}/>}</span>
        <span className="entry-text"><strong>{item.subject || item.source.task}</strong><small>{item.meeting_title} · {labels[item.status] || item.status}{item.rights.can_decide && item.status==='draft' ? ' · your decision' : ''}{item.escalation && item.status==='draft' ? ' · escalated' : ''}</small></span>
      </button>)}
    </section>
    {!draft && <section className="panel artifact-placeholder"><span className="empty-mark" aria-hidden="true"><Mail size={26}/></span><p className="muted">{drafts.length ? 'Choose a draft on the left to read and decide on it.' : queue ? 'When an owner decision is needed, the draft appears here.' : 'Drafts you create appear here for review.'}</p></section>}
    {draft && <section key={draft.id} className={`panel artifact-detail tone-${tone(draft)}`}><div className="row"><h2>{draft.channel==='jira' ? 'Jira ticket draft' : 'Email draft'}</h2><span className={`pill${tone(draft)==='ok' ? ' ok' : tone(draft)==='bad' ? ' bad' : tone(draft)==='wait' ? ' warning' : ' quiet'}`}>{draft.status==='approved' && !draft.approval_valid ? 'Approval outdated' : labels[draft.status] || draft.status}</span></div>
      {draft.escalation && draft.status==='draft' && <p className="escalation-note" role="note">Escalated {new Date(draft.escalation.at).toLocaleString()}: the owner did not decide within {draft.escalation.hours} hours, so the meeting organizer can now approve or reject it too.</p>}
      <p className="muted">Action item: <span dir="auto">{draft.source.task}</span></p>
      <p className="muted">Owner: {draft.source.owner || 'Unresolved'} · Due: {draft.source.deadline || 'Unresolved'}</p>
      {draft.source.evidence.map((e,i)=><blockquote dir="auto" key={i}>{e.quote}</blockquote>)}
      {!draft.source_current && <p role="status" className="error">The source commitment changed. Review it in the meeting and create a new draft.</p>}
      {draft.policy.violations.map(reason=><p className="error" key={reason}>{reason}</p>)}
      {!!draft.draft_warnings?.length && <div className="draft-warnings" role="status"><strong>Check before approving:</strong><ul>{draft.draft_warnings.map(w=><li key={w}>{w}</li>)}</ul></div>}
      {draft.approval && draft.status==='approved' && <p className="muted">Approved by {draft.approval.approved_by_label}{draft.approval.admin_override ? ' (admin override)' : ''}</p>}
      {draft.delivery && <p className={draft.delivery.status==='failed' ? 'error' : 'muted'}>Delivery: {draft.delivery.status.replace('_',' ')}{draft.delivery.detail ? ` · ${draft.delivery.detail}` : ''}{draft.delivery.url && <> · <a href={draft.delivery.url} target="_blank" rel="noreferrer">open issue</a></>}</p>}
      {draft.approval_valid && draft.delivery?.status!=='sent' && draft.delivery?.status!=='sending' && <button className="primary" disabled={busy} onClick={()=>void send()}>{draft.delivery?.status==='failed' ? 'Try again' : draft.channel==='jira' ? 'Create issue now' : 'Send now'}</button>}
      {draft.policy.approvals_required>1 && draft.status!=='approved' && <p className="muted">Policy: a recipient is outside the organization, so two different people must approve.{partial.length ? ` Approved so far by ${partial.map(p=>p.label).join(', ')}; waiting for a second approver.` : ''}</p>}
      <form className="form" onSubmit={e=>{e.preventDefault();void save();}}>
        {draft.channel==='jira' ? <p className="muted">Project {draft.jira?.project_key} · Assignee: {draft.jira?.assignee_name || (draft.jira?.assignee_account_id ? 'linked owner' : 'unassigned')}</p>
          : <label>To<input required aria-label="Draft recipients" value={to} onChange={e=>setTo(e.target.value)} disabled={!editable || busy}/></label>}
        <label>{draft.channel==='jira' ? 'Summary' : 'Subject'}<input aria-label="Subject" dir="auto" required maxLength={200} value={subject} onChange={e=>setSubject(e.target.value)} disabled={!editable || busy}/></label>
        <label>{draft.channel==='jira' ? 'Description' : 'Message'}<textarea aria-label="Message" dir="auto" required maxLength={8000} value={body} onChange={e=>setBody(e.target.value)} disabled={!editable || busy}/></label>
        {editable && <button type="submit" disabled={busy || !dirty}>Save draft changes</button>}
        {decidable && <>
          <label>{override ? 'Override reason (required, recorded in the audit log)' : 'Decision note (optional)'}<textarea aria-label="Decision note" maxLength={2000} value={note} onChange={e=>setNote(e.target.value)} disabled={busy}/></label>
          <div className="review-controls">
            <button type="button" className="primary" disabled={busy || dirty || !draft.policy.can_approve || draft.approval_valid || (override && !note.trim())} onClick={()=>void save('approved')}>{override ? 'Approve as admin override' : 'Approve draft'}</button>
            <button type="button" disabled={busy || dirty || draft.status==='rejected' || (override && !note.trim())} onClick={()=>void save('rejected')}>Reject draft</button></div></>}
        {open && <p className="muted">{dirty ? 'Save your edits before approving. Changes require a new approval.'
          : !decidable ? 'Only the item owner (or the organizer when no owner is linked) can approve this draft.'
          : draft.approval_valid ? (draft.delivery?.status==='sent' ? 'Sent. The approved content was delivered once.' : 'This exact draft is approved. It has not been sent.') : 'Check the recipients, dates and wording before approving.'}</p>}
      </form>
      <button onClick={()=>onMeeting(draft.meeting_id)}>Open source meeting</button>
      <button disabled={busy} onClick={()=>void api<Draft>(`/artifacts/${draft.id}`).then(setDraft).catch(e=>setError(e.message))}>Reload draft</button>
      <details><summary>History ({draft.history.length})</summary>{draft.history.map((event,i)=><p key={i}><strong>{event.action.replaceAll('_',' ')}</strong> · {new Date(event.at).toLocaleString()}{event.actor && ` · ${event.actor}`}{event.admin_override ? ' · admin override' : ''}{event.note && ` · ${event.note}`}</p>)}</details>
    </section>}</div>
  </>;
}
