import { useState, type FormEvent } from "react";
import { supabase } from "./supabase";

export function SignIn() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const { error: signInError } = await supabase.auth.signInWithPassword({ email, password });
    setError(signInError ? "Those details did not sign in." : null);
  }

  return (
    <form onSubmit={submit} aria-label="Sign in" className="sign-in">
      <h1>UnderCover</h1>
      <label>
        Email
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <label>
        Password
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      <button type="submit">Sign in</button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
