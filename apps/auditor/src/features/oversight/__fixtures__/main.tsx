/** Synthetic remote seam harness only; never imported by application entrypoints. */
import { createRoot } from 'react-dom/client';
import { OversightPanel } from '../OversightPanel';
import { en } from '../copy';
import type { Transport } from '../contracts';
import './fixture.css';

const transport: Transport = async (body, signal) => {
  const response = await fetch('/tg/walk/oversight', { method: 'POST', signal,
    headers: { 'Content-Type': 'application/json', 'X-Synthetic-Actor': 'oversight-task-only' },
    body: JSON.stringify(body) });
  const result: unknown = await response.json();
  if (!response.ok) throw new Error('oversight_request_failed');
  return result;
};
const root = document.getElementById('root');
if (root) createRoot(root).render(<main className="mx-auto max-w-2xl space-y-3 p-3">
  <p>Synthetic durable observation — manual completion remains available.</p>
  <button onClick={() => { document.body.dataset.manual = 'completed'; }}>Complete manually</button>
  <OversightPanel runId="run-160" recordId="record-1" checklistVersion="edition-1"
    transport={transport} copy={en} itemLabel={() => 'Tidiness 1'} canReview canAdmin onChanged={() => { /* synthetic host */ }} />
</main>);
