import { useEffect, useState } from "react";
import { api, type ClaimSummary } from "./api";

type Props = { onOpen: (id: string) => void };

export function QueuePage({ onOpen }: Props) {
  const [claims, setClaims] = useState<ClaimSummary[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function load() {
    setClaims(await api.queue());
  }

  useEffect(() => {
    load().catch((error: unknown) => setMessage(String(error)));
  }, []);

  async function dispatch() {
    try {
      await api.dispatch();
      setMessage("Dispatch started. The queue works in the background.");
    } catch (error) {
      setMessage(String(error));
    }
  }

  return (
    <section>
      <header className="toolbar">
        <h2>Claims queue</h2>
        <button type="button" onClick={dispatch}>
          Start dispatch
        </button>
        <button type="button" onClick={() => load()}>
          Refresh
        </button>
      </header>
      {message && <p role="status">{message}</p>}
      {claims === null ? (
        <p>Loading the queue.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Type</th>
              <th>Summary</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <button type="button" className="link" onClick={() => onOpen(claim.claim_id)}>
                    {claim.claim_id}
                  </button>
                </td>
                <td>{claim.claim_type}</td>
                <td>{claim.summary}</td>
                <td>{claim.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
