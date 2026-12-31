import { useCallback, useEffect, useRef, useState } from 'react';
import { reading, type Copy, type Reading, type Transport } from './contracts';

type Props = Readonly<{
  runId: string; recordId: string; checklistVersion: string; onChanged: () => void|Promise<void>;
  transport: Transport; copy: Copy; itemLabel: (code: string) => string;
  canReview: boolean; canAdmin: boolean;
}>;

/** Mounted beside a durable record; never involved in core saving or completion. */
function Panel({ runId, recordId, checklistVersion, onChanged,
  transport, copy, itemLabel, canReview, canAdmin }: Props) {
  const [data, setData] = useState<Reading | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [lastAction,setLastAction]=useState<string|null>(null);
  const [candidate, setCandidate] = useState('');
  const [code, setCode] = useState('');
  const retry = useRef<{ fingerprint: string; id: string } | null>(null);
  const generation = useRef(0);
  const [reviewAttempt,setReviewAttempt]=useState(0);
  const load = useCallback(async (signal?: AbortSignal) => {
    const next = reading(await transport({ run_id: runId, record_id: recordId, action: 'read' }, signal));
    if (next.source.run_id !== runId || next.source.record_id !== recordId
      || next.source.checklist_version !== checklistVersion) throw new Error('stale_source');
    if (!signal?.aborted) { setData(next); setFailed(false); }
    return next;
  }, [transport, runId, recordId, checklistVersion]);
  useEffect(() => {
    generation.current += 1;
    retry.current = null;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let attempts = 0;
    async function poll() {
      try {
        const next = await load(controller.signal);
        if (!controller.signal.aborted && next.state.coverage === 'pending' && ++attempts < 10) {
          timer = setTimeout(() => void poll(), 3000);
        }
      } catch { if (!controller.signal.aborted) setFailed(true); }
    }
    void poll();
    return () => { generation.current += 1; controller.abort(); clearTimeout(timer); };
  }, [load,reviewAttempt]);
  async function act(fields: Record<string, unknown>) {
    if (!data || busy) return;
    const currentGeneration = generation.current;
    const body = { run_id: runId, record_id: recordId, source: data.source, action: 'review', ...fields };
    const fingerprint = JSON.stringify(body);
    const id = retry.current?.fingerprint === fingerprint ? retry.current.id : crypto.randomUUID();
    retry.current = { fingerprint, id };
    setBusy(true);
    try {
      await transport({ ...body, operation_id: id });
      if(fields.kind==='finding_apply')setLastAction(copy.status.applied);
      if (currentGeneration !== generation.current) return;
      retry.current = null;
      await load();
      await onChanged();
    } catch { if (currentGeneration === generation.current) setFailed(true); }
    finally { setBusy(false); }
  }
  const button = 'rounded border px-3 py-2 disabled:opacity-50';
  return <section className="space-y-2 rounded border p-3" aria-label={copy.title}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-semibold">{copy.title}</h3>
      <button className={button} disabled={busy} onClick={() => void load().catch(() => { setFailed(true); })}>{copy.refresh}</button>
    </div>
    {failed && <p role="alert">{copy.error}</p>}
    {lastAction&&<p role="status">{lastAction}</p>}
    {data && <>
      <p role="status">{copy.coverage[data.state.coverage]}</p>
      {data.state.coverage==='unavailable'&&canReview&&<button className={button} disabled={busy} onClick={()=>{
        setBusy(true);void transport({run_id:runId,record_id:recordId,action:'recover'})
          .then(()=>{setReviewAttempt(value=>value+1);}).catch(()=>{setFailed(true);}).finally(()=>{setBusy(false);});
      }}>{copy.recover}</button>}
      {data.state.suggestions.map((s, index) => <article key={`${data.source.revision}:${index}`} className="space-y-2 border-t py-2">
        <p className="font-medium">{itemLabel(s.code)}</p><p className="break-words">{s.wording}</p>
        <p>{copy.status[s.status]}</p>
        {canReview && s.status === 'pending' && <div className="flex gap-2">
          <button className={button} disabled={busy} onClick={() => void act({ kind: 'suggestion', index, cas: s.cas, accept: true })}>{copy.accept}</button>
          <button className={button} disabled={busy} onClick={() => void act({ kind: 'suggestion', index, cas: s.cas, accept: false })}>{copy.reject}</button>
        </div>}
        {canReview && s.status === 'accepted_pending' && <button className={button} disabled={busy}
          onClick={() => void act({ kind: 'finding_apply', index, cas: s.cas })}>{copy.apply}</button>}
      </article>)}
      {canReview && <form className="flex flex-wrap gap-2 border-t pt-2" onSubmit={e => {
        e.preventDefault(); void act({ kind: 'proposal', candidate, code, category: 'synonym' });
      }}>
        <label className="min-w-0 flex-1">{copy.candidate}<input className="block w-full rounded border p-2" maxLength={500} required value={candidate} onChange={e => { setCandidate(e.target.value); }} /></label>
        <label>{copy.code}<input className="block w-28 rounded border p-2" required value={code} onChange={e => { setCode(e.target.value); }} /></label>
        <button className={button} disabled={busy}>{copy.propose}</button>
      </form>}
      {canAdmin && data.proposals.map(p => <article key={p.id} className="space-y-2 border-t py-2">
        <p>{p.candidate} · {itemLabel(p.code)}</p><p>{copy.status[p.status]}</p>
        {p.status === 'pending' && <div className="flex gap-2">{[true, false].map(accept => <button key={String(accept)} className={button} disabled={busy}
          onClick={() => void act({ kind: 'proposal_decision', id: p.id, cas: p.cas, accept })}>{accept ? copy.accept : copy.reject}</button>)}</div>}
        {p.status === 'accepted_pending' && <button className={button} disabled={busy}
          onClick={() => void act({ kind: 'proposal_apply', id: p.id, cas: p.cas })}>{copy.apply}</button>}
      </article>)}
    </>}
  </section>;
}

export function OversightPanel(props: Props) {
  return <Panel key={`${props.runId}:${props.recordId}:${props.checklistVersion}`} {...props} />;
}
