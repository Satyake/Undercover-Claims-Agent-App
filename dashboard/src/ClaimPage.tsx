import { useEffect, useState } from "react";
import { api, type Detail } from "./api";

type Props = { claimId: string; onBack: () => void };

export function ClaimPage({ claimId, onBack }: Props) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .claim(claimId)
      .then((next) => active && setDetail(next))
      .catch((error: unknown) => active && setMessage(String(error)));
    return () => {
      active = false;
    };
  }, [claimId]);

  async function load() {
    setDetail(await api.claim(claimId));
  }

  async function act(action: () => Promise<unknown>, done: string) {
    try {
      await action();
      setMessage(done);
      await load();
    } catch (error) {
      setMessage(String(error));
    }
  }

  if (detail === null) {
    return <p>{message ?? "Loading the claim."}</p>;
  }

  return (
    <section>
      <button type="button" className="link" onClick={onBack}>
        Back to the queue
      </button>
      <h2>{detail.claim.claim_id}</h2>
      <p>{detail.claim.summary}</p>
      <p>
        Status: <strong>{detail.status}</strong>
      </p>
      <h3>Story</h3>
      <p>{detail.claim.story}</p>
      <h3>Decision</h3>
      {detail.decision ? (
        <p>
          {detail.decision.decision} for ${detail.decision.payout.toFixed(2)}: {detail.decision.reason}
        </p>
      ) : (
        <p>No decision yet.</p>
      )}
      <h3>Steps</h3>
      <ol>
        {detail.steps.map((step) => (
          <li key={step.seq}>
            {step.step === "security_check"
              ? `Security check: ${step.detail.instructions_found ? "instructions found" : "no instructions"}. ${String(step.detail.reason ?? "")}`
              : step.step}
          </li>
        ))}
      </ol>
      <p>Model cost: ${detail.cost.toFixed(4)}</p>
      <div className="actions">
        <button type="button" onClick={() => act(() => api.runClaim(claimId), "Run started.")}>
          Run this claim
        </button>
        {detail.status === "waiting_for_signoff" && (
          <button type="button" onClick={() => act(() => api.signOff(claimId), "Signed off and paid.")}>
            Sign off
          </button>
        )}
      </div>
      {message && <p role="status">{message}</p>}
    </section>
  );
}
