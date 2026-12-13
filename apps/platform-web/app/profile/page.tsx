"use client";

import { api } from "@/lib/api";
import type { Profile } from "@/lib/types";
import { ConceptTag } from "@/components/Art";
import { BadgeTile, LoadFailed, PlayerCard } from "@/components/game-ui";
import { NewGameButton } from "@/components/Prefs";
import { Icon, LinkButton, Loading, useLoad } from "@/components/ui";

export default function ProfilePage() {
  const loaded = useLoad<Profile>("profile", (signal) => api("/profile", { signal }));
  const profile = loaded.data;
  return (
    <div className="stack-lg">
      <div className="page-head">
        <div><h1>Builder profile</h1><p>Your level, badges and counts on this computer. Each number is counted from something Kiln recorded when it happened.</p></div>
        <NewGameButton />
      </div>
      {profile === null && loaded.loading ? <Loading label="Loading profile" lines={4} /> : null}
      {profile === null && loaded.error ? <LoadFailed error={loaded.error} onRetry={loaded.reload} what="your profile" /> : null}
      {profile ? (
        <>
          <PlayerCard profile={profile} action={<LinkButton href="/settings#account" icon="edit">{profile.named ? "Change name" : "Set a name"}</LinkButton>} />

          <section className="panel stack" aria-labelledby="badges-title">
            <div className="panel-head"><h2 id="badges-title">Badges</h2>
              <span className="row-tight"><span className="small muted">{profile.badges.filter((b) => b.earned).length} of {profile.badges.length} earned</span><ConceptTag inline /></span></div>
            <ul className="badge-grid">{profile.badges.map((b) => <BadgeTile key={b.id} badge={b} />)}</ul>
          </section>

          <div className="split-2">
            <section className="panel stack" aria-labelledby="xp-title">
              <div className="panel-head"><h2 id="xp-title">Where the experience came from</h2><span className="small muted">{profile.xp} XP</span></div>
              <div className="table-wrap" tabIndex={0} role="region" aria-label="Experience by source table">
                <table className="table">
                  <thead><tr><th scope="col">What you did</th><th scope="col">Times</th><th scope="col">XP</th></tr></thead>
                  <tbody>
                    {profile.sources.map((s) => (
                      <tr key={s.id}><td>{s.label}<div className="small muted">{s.rule}</div></td><td>{s.count}</td><td>{s.xp}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="small muted">Level {profile.next.level} needs {profile.next.at_xp} XP in total. Nothing can be bought, and there are no streaks or timers.</p>
            </section>
            <section className="panel stack" aria-labelledby="quests-title">
              <div className="panel-head"><h2 id="quests-title">Setup quests</h2><span className="small muted">{profile.quests.done} of {profile.quests.total}</span></div>
              <ul className="quest-steps">
                {profile.quests.items.map((q) => (
                  <li key={q.id} className={`quest-step${q.done ? " is-done" : ""}`}>
                    <span className="quest-box" aria-hidden="true">{q.done ? <Icon name="check" size={12} /> : null}</span>
                    <span>{q.title}{q.done ? <span className="sr-only"> (done)</span> : null}</span>
                  </li>
                ))}
              </ul>
              <p className="small muted">Done once in any project. Each project keeps its own list on its overview page.</p>
            </section>
          </div>
          <p className="small muted">{profile.counted_from} Plays by other people are not counted: nothing leaves this computer, so there is no number to show.</p>
        </>
      ) : null}
    </div>
  );
}
