import { useEffect, useState } from 'react';
import { Video, Square, X, ArrowRight } from 'lucide-react';
import { apiFetch } from './api';
import { useDetails } from './ui';

type BotSession = { id: string; title: string; meeting_url: string; state: string; message: string;
  recorded_bytes: number; uploaded_chunks: number; remote_tracks: number; elapsed_seconds?: number;
  meeting_id?: string; job?: { progress: number; message: string };
  capture_stats?: { peak?: number; audio_context_state?: string; playback_errors?: number };
  events: { at: string; state: string; message: string }[] };
type Capabilities = { playwright_installed: boolean; ffmpeg_available: boolean; google_login_available: boolean };
const terminal = new Set(['completed', 'failed', 'cancelled']);
async function api<T>(path: string, body?: object): Promise<T> {
  const response = await apiFetch(`/api/meet/bots${path}`, body ? {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : undefined);
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the Meet link, title and recording confirmation.');
  return data;
}

const stateLabel: Record<string, string> = { needs_login: 'needs sign-in' };
const showState = (state: string) => stateLabel[state] || state.replaceAll('_', ' ');

export function MeetingBot({ onReady, embedded = false }: { onReady: (id: string) => Promise<void>; embedded?: boolean }) {
  const details = useDetails();
  const [url, setUrl] = useState('');
  const [title, setTitle] = useState('Google Meet session');
  const [name, setName] = useState('MeetMind Notetaker');
  const [duration, setDuration] = useState(60);
  const [language, setLanguage] = useState('auto');
  const [consent, setConsent] = useState(false);
  const [id, setId] = useState<string | null>(() => localStorage.getItem('meetmind-bot-id'));
  const [session, setSession] = useState<BotSession | null>(null);
  const [sessions, setSessions] = useState<BotSession[]>([]);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [googleLoginMessage, setGoogleLoginMessage] = useState('');
  const active = Boolean(id && (!session || !terminal.has(session.state)));
  useEffect(() => {
    Promise.all([api<Capabilities>('/capabilities').then(setCapabilities), api<BotSession[]>('').then(setSessions)])
      .catch(e => setError(e.message));
  }, []);
  useEffect(() => {
    if (!id) return;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const result = await api<BotSession>(`/${id}`);
        if (disposed) return;
        setSession(result);
        if (terminal.has(result.state)) {
          localStorage.removeItem('meetmind-bot-id');
          api<BotSession[]>('').then(list => { if (!disposed) setSessions(list); }).catch(() => {});
        } else timer = setTimeout(poll, 1500);
      } catch (e) {
        if (!disposed) { setError((e as Error).message); timer = setTimeout(poll, 3000); }
      }
    };
    void poll();
    return () => { disposed = true; clearTimeout(timer); };
  }, [id]);
  async function start() {
    if (busy || active) return;
    setBusy(true); setError('');
    try {
      const result = await api<BotSession>('', { title, meeting_url: url, display_name: name,
        max_duration_minutes: duration, consent_confirmed: consent, input_language: language });
      localStorage.setItem('meetmind-bot-id', result.id); setSession(result); setId(result.id);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  async function command(action: string) {
    if (!id || busy) return;
    setBusy(true); setError('');
    try { setSession(await api<BotSession>(`/${id}/${action}`, {})); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  async function signInToGoogle() {
    if (busy || active) return;
    setBusy(true); setError(''); setGoogleLoginMessage('');
    try {
      const result = await api<{ message: string }>('/login', {});
      setGoogleLoginMessage(result.message);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  return <>{!embedded && <div className="page-head"><div><h1>Live Google Meet</h1>
    <p className="muted">Send a note-taker into a meeting that is happening now. The host lets it in; when you stop it, MeetMind makes a transcript on this computer.</p></div>
    <span className={`bot-orb${active ? ' live' : ''}`} aria-hidden="true"><Video size={26}/></span></div>}
    {error && <p role="alert" className="error">{error}</p>}
    {capabilities && (!capabilities.playwright_installed || !capabilities.ffmpeg_available) && <p className="error">The note-taker isn't set up on this computer yet. Ask whoever installed MeetMind to add the bot extra, Google Chrome and FFmpeg.</p>}
    <form className="panel form" onSubmit={e => { e.preventDefault(); void start(); }}>
      <div className="bot-google-login">
        <button type="button" disabled={busy || active || !capabilities?.google_login_available} onClick={() => void signInToGoogle()}>Sign in to Google first</button>
        <small>Opens regular Chrome with MeetMind’s dedicated bot profile. Sign in there, close that window, then send the bot.</small>
        {googleLoginMessage && <p role="status" className="muted">{googleLoginMessage}</p>}
      </div>
      <label>Google Meet link<input type="url" required disabled={active || busy} value={url} onChange={e => setUrl(e.target.value)} placeholder="https://meet.google.com/abc-defg-hij"/></label>
      <label>Meeting title<input required maxLength={200} disabled={active || busy} value={title} onChange={e => setTitle(e.target.value)}/></label>
      <label>Guest bot name<input required maxLength={80} disabled={active || busy} value={name} onChange={e => setName(e.target.value)}/><small>If Google requires sign-in, use a dedicated bot account. Meet uses that account’s display name.</small></label>
      <label>Maximum recording minutes<input type="number" min={1} max={120} required disabled={active || busy} value={duration} onChange={e => setDuration(Number(e.target.value))}/></label>
      <label>Speech language<select disabled={active || busy} value={language} onChange={e => setLanguage(e.target.value)}><option value="auto">Detect automatically</option><option value="en">English</option><option value="ur">Urdu</option><option value="roman-ur">Urdu (Roman Urdu input)</option></select><small>Choose a known language for short recordings. Urdu speech is normally transcribed in Urdu script.</small></label>
      <label className="bot-consent"><input type="checkbox" required disabled={active || busy} checked={consent} onChange={e => setConsent(e.target.checked)}/>The host and participants know this bot will record the meeting audio.</label>
      <button className="primary" disabled={active || busy || !consent || !capabilities?.playwright_installed || !capabilities.ffmpeg_available}><Video size={17}/>{busy ? 'Starting…' : 'Send bot to meeting'}</button>
    </form>
    {session && <section className="panel bot-status" aria-live="polite"><div className="row"><h2>{session.title}</h2><span className={`pill${session.state==='failed'?' warning':''}`}>{showState(session.state)}</span></div>
      <p>{session.message}</p>{details && <p className="muted">{session.uploaded_chunks} audio chunks · {(session.recorded_bytes/1024).toFixed(1)} KB uploaded · {session.remote_tracks} incoming audio tracks</p>}
      {session.state==='recording' && session.capture_stats && <>
        <label>Incoming audio level<meter min={0} max={128} value={session.capture_stats.peak || 0} aria-label="Peak incoming audio level"/></label>
        <p className="muted">{(session.capture_stats.peak || 0)>0 ? 'Sound has been detected during this recording.' : 'Waiting for incoming sound. Track count alone does not mean speech is arriving.'}</p>
        {(session.elapsed_seconds || 0)>=10 && session.capture_stats.peak===0 && <p role="status" className="error">No audio signal has reached the recorder. The bot is listening to incoming Meet audio, not your local microphone. If participants are speaking, try MeetMind Capture from the active meeting tab.</p>}
      </>}
      {session.state==='needs_login' && <p className="muted">Google blocked sign-in inside the automated bot window. Cancel this attempt, use “Sign in to Google first” above, then close the Chrome window and launch the bot again. Passwords and verification codes stay in Chrome.</p>}
      {session.job && <><p className="muted">{session.job.message}</p><progress max={100} value={session.job.progress} aria-label="Bot transcription progress"/></>}
      <div className="bot-controls">
        {session.state==='needs_login' && <button disabled={busy} onClick={() => void command('resume')}>Continue after sign-in</button>}
        {active && session.state!=='transcribing' && <><button disabled={busy} onClick={() => void command('stop')}><Square size={15}/>Stop and transcribe</button><button disabled={busy} onClick={() => void command('cancel')}><X size={15}/>Cancel and discard</button></>}
        {session.meeting_id && <button className="primary" onClick={() => void onReady(session.meeting_id!)}>Open transcript<ArrowRight size={17}/></button>}
      </div>
      {!!session.events.length && <details><summary>Session history</summary>{session.events.map((event,i) => <p className="muted" key={i}>{new Date(event.at).toLocaleTimeString()} · {event.state.replaceAll('_',' ')} · {event.message}</p>)}</details>}
    </section>}
    {!!sessions.length && <section className="panel bot-history"><h2>Recent note-taker sessions</h2>{sessions.map(item => <button className="meeting panel" key={item.id} onClick={() => { setSession(item); setId(item.id); }}><div><h3>{item.title}</h3><p className="muted">{showState(item.state)}</p></div><ArrowRight size={17}/></button>)}</section>}
  </>;
}
