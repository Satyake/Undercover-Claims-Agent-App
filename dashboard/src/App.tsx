import { useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { supabase } from "./supabase";
import { SignIn } from "./SignIn";
import { QueuePage } from "./QueuePage";
import { ClaimPage } from "./ClaimPage";

export function App() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [openClaim, setOpenClaim] = useState<string | null>(null);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = supabase.auth.onAuthStateChange((_event, next) => setSession(next));
    return () => data.subscription.unsubscribe();
  }, []);

  if (session === undefined) {
    return <p>Loading.</p>;
  }
  if (session === null) {
    return <SignIn />;
  }
  return (
    <main>
      <nav className="top">
        <span>UnderCover</span>
        <button type="button" onClick={() => supabase.auth.signOut()}>
          Sign out
        </button>
      </nav>
      {openClaim ? (
        <ClaimPage claimId={openClaim} onBack={() => setOpenClaim(null)} />
      ) : (
        <QueuePage onOpen={setOpenClaim} />
      )}
    </main>
  );
}
