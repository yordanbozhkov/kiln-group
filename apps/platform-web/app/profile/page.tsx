"use client";

import { useEffect } from "react";
import { ConceptTag } from "@/components/Art";
import { BadgeTile, LoadFailed, PlayerCard } from "@/components/game-ui";
import { NewGameButton } from "@/components/Prefs";
import { refreshProfile, useProfileState } from "@/components/Shell";
import { Icon, LinkButton, Loading } from "@/components/ui";

/** The table counts awards, not things made: a world fired after the daily limit is a world, but earns nothing. */
const SOURCE_NAMES: Record<string, string> = { world: "Worlds that earned XP", first_world: "First world fired" };

export default function ProfilePage() {
  // The same copy the header chip uses, read again when this page opens so the numbers are current.
  const loaded = useProfileState();
  useEffect(() => { void refreshProfile(true); }, []);
  const profile = loaded.profile;
  return (
    <div className="stack-lg">
      <div className="page-head">
        <div><h1>Builder profile</h1><p>Your builder level, badges and counts on this computer. They describe what you have made with Kiln; they are not a score in any game. Each number is counted from something Kiln recorded when it happened.</p></div>
        <NewGameButton />
      </div>
      {profile === null && loaded.failure === null ? <Loading label="Loading profile" lines={4} minHeight={360} /> : null}
      {profile === null && loaded.failure !== null && !loaded.loading ? <LoadFailed error={loaded.failure} onRetry={() => void refreshProfile(true)} what="your profile" /> : null}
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
                  <thead><tr><th scope="col">What earned it</th><th scope="col">Times it earned XP</th><th scope="col">XP</th></tr></thead>
                  <tbody>
                    {profile.sources.map((s) => (
                      <tr key={s.id}><td>{SOURCE_NAMES[s.id] ?? s.label}<div className="small muted">{s.rule}</div></td><td>{s.count}</td><td>{s.xp}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="small muted">This table counts what earned experience, so a row can be lower than the count on the card above: “Worlds fired” on the card is every world you have built, one per build, and a copy that was not changed earns nothing. Level {profile.next.level} needs {profile.next.at_xp} XP in total. Nothing can be bought, and there are no streaks or timers.</p>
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
