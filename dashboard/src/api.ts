import { supabase } from "./supabase";

export type ClaimSummary = {
  claim_id: string;
  status: string;
  claim_type: string;
  summary: string;
  position: number;
};

export type Detail = {
  claim: {
    claim_id: string;
    story: string;
    summary: string;
    items: { description: string; amount: number }[];
    amount_claimed: number;
  };
  status: string;
  decision: { decision: string; payout: number; reason: string; over_approval_limit: boolean } | null;
  paid: number;
  steps: { seq: number; step: string; detail: Record<string, unknown> }[];
  cost: number;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function authHeader(): Promise<Record<string, string>> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", ...(await authHeader()) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const text = await response.text();
    throw new ApiError(response.status, text);
  }
  return (await response.json()) as T;
}

export const api = {
  queue: () => request<ClaimSummary[]>("GET", "/api/claims"),
  claim: (id: string) => request<Detail>("GET", `/api/claims/${id}`),
  signOff: (id: string) => request<unknown>("POST", `/api/claims/${id}/sign-off`),
  runClaim: (id: string) => request<unknown>("POST", `/api/claims/${id}/run`),
  dispatch: () => request<unknown>("POST", "/api/dispatch"),
};
