import { useState } from "react";
import { Loading } from "../../components/ui";
import { usePoll } from "../../lib/usePoll";
import type { ActivityEvent, Metrics } from "./admin";
import { admin, when } from "./admin";
import { Page } from "./Console";

const WINDOWS = [7, 14, 30];

const TABS = [
  { key: "ops", label: "Operations" },
  { key: "trust", label: "Trust" },
  { key: "classifier", label: "Classifier" },
  { key: "activity", label: "Activity" },
] as const;

type TabKey = (typeof TABS)[number]["key"];

/** Pilot monitoring (MON-1): the six signals plus engine health, grouped into tabs. */
export function Monitoring() {
  const [days, setDays] = useState(14);
  const [tab, setTab] = useState<TabKey>("ops");
  const { data, error, loading } = usePoll(() => admin.metrics(days), 60_000, [days]);

  return (
    <Page
      title="Monitoring"
      intro="Pickup speed, trust, and classifier drift over the pilot."
      actions={
        <div className="seg" role="group" aria-label="Time window">
          {WINDOWS.map((d) => (
            <button key={d} className={d === days ? "seg-on" : ""} onClick={() => setDays(d)}>
              {d}d
            </button>
          ))}
        </div>
      }
    >
      <div className="seg dash-tabs" role="tablist" aria-label="Monitoring sections">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={t.key === tab}
            className={t.key === tab ? "seg-on" : ""}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>
      {loading && !data && <Loading label="Loading metrics" />}
      {error && !data && <p className="muted">Could not load metrics. Retrying.</p>}
      {data && <Signals m={data} tab={tab} />}
    </Page>
  );
}

function Signals({ m, tab }: { m: Metrics; tab: TabKey }) {
  return (
    <div className="dash">
      {tab === "ops" && <OpsTab m={m} />}
      {tab === "trust" && <TrustTab m={m} />}
      {tab === "classifier" && <ClassifierTab m={m} />}
      {tab === "activity" && <ActivityTab m={m} />}
    </div>
  );
}

/** Is the engine running, are pickups finishing on time, are messages getting out. */
function OpsTab({ m }: { m: Metrics }) {
  const health = m.engine_health;
  return (
    <>
      <Section title="Engine health">
        <div className="grid-4">
          <Stat label="Last tick" value={health.last_tick_at ? when(health.last_tick_at) : "never"} />
          <Stat label="Jobs waiting" value={health.pending_jobs} />
          <Stat label="Jobs in error" value={health.jobs_in_error} tone={health.jobs_in_error ? "amber" : undefined} />
          <Stat label="Jobs failed" value={health.failed_jobs} tone={health.failed_jobs ? "amber" : undefined} />
        </div>
      </Section>

      <Section title="S6 · Time to completion" note={`Target ${m.s6_completion.target_minutes} min`}>
        <div className="grid-3">
          <Stat label="Median" value={fmtMin(m.s6_completion.median_minutes)} />
          <Stat label="Completed" value={m.s6_completion.completed} />
          <Stat label="Over target" value={pct(m.s6_completion.over_target_rate)} tone={over(m.s6_completion.over_target_rate)} />
        </div>
        <Spark points={m.s6_completion.trend.map((t) => t.median_minutes)} label="median minutes" />
      </Section>

      <Section title="S5 · Delivery">
        <div className="grid-4">
          <Stat label="SMS delivered" value={pct(m.s5_delivery.sms.delivery_rate)} />
          <Stat label="SMS sent" value={m.s5_delivery.sms.sent} />
          <Stat label="SMS failed" value={m.s5_delivery.sms.failed} tone={m.s5_delivery.sms.failed ? "amber" : undefined} />
          <Stat
            label="USSD response"
            value={m.s5_delivery.ussd.pending ? "pending" : pct(m.s5_delivery.ussd.response_rate)}
          />
        </div>
        {m.s5_delivery.ussd.pending && <p className="muted">USSD has no data until a gateway is live.</p>}
      </Section>
    </>
  );
}

/** Overrides, disputes, and collusion flags: the signals that catch abuse. */
function TrustTab({ m }: { m: Metrics }) {
  return (
    <>
      <Section title="S2 · Rider overrides" note={`Overall ${pct(m.s2_override.overall_rate)} of ${m.s2_override.decisions} decisions`}>
        {m.s2_override.by_rider.length === 0 ? (
          <p className="muted">No rider decisions in this window.</p>
        ) : (
          <Bars
            rows={m.s2_override.by_rider.slice(0, 8).map((r) => ({
              label: r.rider_name ?? "Unknown rider",
              value: r.rate,
              extra: `${r.overrides}/${r.decisions}`,
            }))}
            max={1}
            asPct
          />
        )}
      </Section>

      <Section title="S4 · Disputes" note={`${pct(m.s4_disputes.rate)} of ${m.s4_disputes.completed} completed`}>
        <div className="grid-3">
          <Stat label="Raised" value={m.s4_disputes.raised} />
          <Stat label="Completed" value={m.s4_disputes.completed} />
          <Stat label="Rate" value={pct(m.s4_disputes.rate)} />
        </div>
        {m.s4_disputes.by_outcome.length > 0 && (
          <ul className="dash-list">
            {m.s4_disputes.by_outcome.map((o, i) => (
              <li key={i}>
                <span>{o.outcome.replace("_", " ")}</span>
                <span className="muted">
                  {o.status} · {o.n}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section
        title="MON-4 · Flags"
        note={`Pairs with ${m.flags.min_pairings}+ shared pickups, completions under ${m.flags.fast_under_minutes} min`}
      >
        {m.flags.repeat_pairings.length === 0 && m.flags.fast_completions.length === 0 ? (
          <p className="muted">No flags in this window.</p>
        ) : (
          <div className="grid-2">
            <div>
              <h3 className="dash-subhead">Repeat household / rider pairs</h3>
              {m.flags.repeat_pairings.length === 0 ? (
                <p className="muted">None.</p>
              ) : (
                <ul className="dash-list">
                  {m.flags.repeat_pairings.map((p, i) => (
                    <li key={i}>
                      <span>{p.rider_name ?? p.rider_id.slice(0, 8)}</span>
                      <span className="muted">{p.pickups} pickups</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h3 className="dash-subhead">Unusually fast completions</h3>
              {m.flags.fast_completions.length === 0 ? (
                <p className="muted">None.</p>
              ) : (
                <ul className="dash-list">
                  {m.flags.fast_completions.slice(0, 10).map((f) => (
                    <li key={f.pickup_id}>
                      <span>{when(f.completed_at)}</span>
                      <span className="muted">{f.minutes} min</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </Section>
    </>
  );
}

/** Classifier quality: how confident it is, and how often it was wrong. */
function ClassifierTab({ m }: { m: Metrics }) {
  return (
    <>
      <Section title="S1 · Classifier confidence" note="By declared plastic type">
        <Bars rows={m.s1_confidence.by_type.map((t) => ({ label: t.declared_type, value: t.avg_confidence, extra: `${t.n}` }))} max={1} asPct />
        <Spark points={m.s1_confidence.trend.map((t) => t.avg_confidence)} label="avg confidence" />
      </Section>

      <Section
        title="S3 · False accept / reject"
        note={m.s3_false_rates.pending ? "Builds up from audit samples" : undefined}
      >
        <div className="grid-3">
          <Stat label="Audited" value={m.s3_false_rates.audited} />
          <Stat label="False accept" value={pct(m.s3_false_rates.false_accept_rate)} />
          <Stat label="False reject" value={pct(m.s3_false_rates.false_reject_rate)} />
        </div>
      </Section>
    </>
  );
}

/** The detailed activity log: the newest rows of the event log, under the KPIs. */
function ActivityTab({ m }: { m: Metrics }) {
  return (
    <Section title="Activity log" note={`Newest first, last ${m.window_days} days`}>
      {m.activity.length === 0 ? (
        <p className="muted">No events in this window.</p>
      ) : (
        <ul className="log">
          {m.activity.map((e, i) => (
            <LogRow key={i} e={e} />
          ))}
        </ul>
      )}
    </Section>
  );
}

function LogRow({ e }: { e: ActivityEvent }) {
  return (
    <li className="log-row">
      <span className="log-at">{when(e.at)}</span>
      <span className="log-name">{e.name}</span>
      <span className="log-actor">{e.actor}</span>
      <span className="log-detail muted">{summarise(e.payload)}</span>
    </li>
  );
}

/** A compact one-line view of an event payload: key=value pairs, ids shortened. */
function summarise(payload: Record<string, unknown>): string {
  const parts = Object.entries(payload).map(([k, v]) => {
    const s = typeof v === "string" ? v : JSON.stringify(v);
    const short = s.length > 20 && /^[0-9a-f-]{20,}$/i.test(s) ? `${s.slice(0, 8)}…` : s;
    return `${k}=${short}`;
  });
  return parts.join("  ");
}

function Section({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="dash-section">
      <header>
        <h2>{title}</h2>
        {note && <span className="muted">{note}</span>}
      </header>
      {children}
    </section>
  );
}

function Stat({ label, value, tone }: { label: string; value: string | number; tone?: "amber" }) {
  return (
    <div className={`stat ${tone === "amber" ? "stat-amber" : ""}`}>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

function Bars({ rows, max, asPct }: { rows: { label: string; value: number | null; extra?: string }[]; max: number; asPct?: boolean }) {
  if (rows.length === 0) return <p className="muted">No data yet.</p>;
  return (
    <div className="bars">
      {rows.map((r, i) => (
        <div className="bar-row" key={i}>
          <span className="bar-label">{r.label}</span>
          <span className="bar-track">
            <span className="bar-fill" style={{ width: `${((r.value ?? 0) / max) * 100}%` }} />
          </span>
          <span className="bar-value">
            {asPct ? pct(r.value) : (r.value ?? "–")}
            {r.extra && <span className="muted"> {r.extra}</span>}
          </span>
        </div>
      ))}
    </div>
  );
}

/** A tiny inline line chart. No dependency: just an SVG polyline. */
function Spark({ points, label }: { points: (number | null)[]; label: string }) {
  const values = points.filter((p): p is number => p !== null);
  if (values.length < 2) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const w = 320;
  const h = 44;
  const step = w / (values.length - 1);
  const d = values.map((v, i) => `${i * step},${h - ((v - min) / span) * h}`).join(" ");
  return (
    <svg className="spark" viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`${label} trend`} preserveAspectRatio="none">
      <polyline points={d} fill="none" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

function pct(rate: number | null): string {
  return rate === null ? "–" : `${Math.round(rate * 100)}%`;
}

function over(rate: number | null): "amber" | undefined {
  return rate !== null && rate > 0.2 ? "amber" : undefined;
}

function fmtMin(minutes: number | null): string {
  if (minutes === null) return "–";
  if (minutes < 90) return `${Math.round(minutes)} min`;
  return `${(minutes / 60).toFixed(1)} h`;
}
