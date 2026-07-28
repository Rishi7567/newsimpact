"use client";

import { useEffect, useState } from "react";
import {
  getEvaluation,
  getStorage,
  getTrackRecord,
  signalsExportUrl,
  type Evaluation,
  type Storage,
  type TrackRecord,
} from "@/lib/evaluation";
import EmptyState from "./EmptyState";
import DailyLedger from "./DailyLedger";

function pct(n?: number | null) {
  return n == null ? "—" : `${(n * 100).toFixed(0)}%`;
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-md border border-edge bg-panel2 p-2.5">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-muted">{title}</div>
      <div className="mt-1 text-[13px] text-ink">{children}</div>
    </div>
  );
}

export default function EvaluationPanel() {
  const [ev, setEv] = useState<Evaluation | null>(null);
  const [tr, setTr] = useState<TrackRecord | null>(null);
  const [storage, setStorage] = useState<Storage | null>(null);
  const [noApi, setNoApi] = useState(false);

  useEffect(() => {
    getEvaluation().then((e) => (e ? setEv(e) : setNoApi(true)));
    getTrackRecord().then(setTr);
    getStorage().then(setStorage);
  }, []);

  if (noApi) {
    return (
      <aside className="flex h-full flex-col gap-3 rounded-lg border border-edge bg-panel p-3">
        <h2 className="text-xs font-semibold uppercase tracking-widest text-muted">Proof</h2>
        <EmptyState title="Backend offline">
          The measured metrics — stance accuracy, meta-labeling, event studies — are computed
          live by the API. Start it to see the numbers.
        </EmptyState>
      </aside>
    );
  }

  const s = ev?.stance;
  const m = ev?.meta_labeler;
  const es = ev?.event_study?.result;
  const g = ev?.ripple_graph;

  return (
    <aside className="flex h-full flex-col gap-3 overflow-y-auto rounded-lg border border-edge bg-panel p-3">
      <h2 className="text-xs font-semibold uppercase tracking-widest text-muted">
        Proof — measured &amp; checkable
      </h2>

      {s && (
        <Card title="Stance model (hawkish/dovish)">
          acc <b>{pct(s.accuracy)}</b> · macro-F1 <b>{s.macro_f1?.toFixed(2) ?? "—"}</b>
          <div className="mt-0.5 text-[11px] text-muted">
            {pct(s.selective_accuracy)} on confident calls (≥{s.threshold}, {pct(s.coverage)} coverage)
          </div>
        </Card>
      )}

      {m && (
        <Card title="Meta-labeling (triple-barrier)">
          base <b>{pct(m.base_acc)}</b> → <b>{pct(m.selective_precision)}</b> precision @≥{m.threshold}
          <div className="mt-0.5 text-[11px] text-muted">
            {pct(m.coverage)} coverage · {m.samples.toLocaleString()} samples
          </div>
        </Card>
      )}

      {es && (
        <Card title="Event study — NVDA post-FOMC">
          CAR <b className="text-up">+{es.mean_car_pct}%</b> · t={es.t} · p=<b>{es.p}</b>
          <div className="mt-0.5 text-[11px] text-muted">n={es.n} events (2022–24), market-model abnormal return</div>
        </Card>
      )}

      {g && (
        <Card title="Ripple graph">
          <b>{g.nodes}</b> nodes · <b>{g.edges.toLocaleString()}</b> edges
          <div className="mt-0.5 text-[11px] text-muted">residual co-movement (market beta removed)</div>
        </Card>
      )}

      {/* B5: the live scoreboard — logged before outcomes, losses included */}
      {tr && (
        <Card title={`Live track record (${tr.horizon_trading_days}-day calls)`}>
          {tr.evaluated > 0 ? (
            <>
              hit rate{" "}
              <b className={tr.hit_rate != null && tr.hit_rate >= 0.5 ? "text-up" : "text-down"}>
                {tr.hit_rate != null ? `${(tr.hit_rate * 100).toFixed(0)}%` : "—"}
              </b>{" "}
              on <b>{tr.evaluated}</b> scored calls
              <span className="text-muted"> · {tr.pending} pending</span>
              {tr.high_conviction && tr.high_conviction.evaluated > 0 && (
                <div className="mt-1 rounded bg-bg px-2 py-1 text-[12px]">
                  <span className="text-muted">committed calls (≥{Math.round(tr.high_conviction.threshold * 100)}%): </span>
                  <b
                    className={
                      tr.high_conviction.hit_rate != null && tr.high_conviction.hit_rate >= 0.5
                        ? "text-up"
                        : "text-down"
                    }
                  >
                    {tr.high_conviction.hit_rate != null
                      ? `${(tr.high_conviction.hit_rate * 100).toFixed(0)}%`
                      : "—"}
                  </b>{" "}
                  <span className="text-muted">
                    ({tr.high_conviction.hits}/{tr.high_conviction.evaluated}) — we abstain on the rest
                  </span>
                </div>
              )}
              {tr.calibration_status && (
                <div className="mt-1 text-[10px] leading-snug text-muted/80">
                  {tr.calibration_status.fitted
                    ? `Confidence is self-calibrating from ${tr.calibration_status.samples} resolved calls.`
                    : `Calibration starts once ${tr.calibration_status.min_samples}+ calls resolve (now ${tr.calibration_status.samples}).`}
                </div>
              )}
              {tr.by_horizon && tr.by_horizon.length > 0 && (
                <div className="mt-1.5">
                  <div className="text-[10px] uppercase tracking-wide text-muted">Accuracy by horizon</div>
                  <div className="mt-1 flex flex-col gap-1">
                    {tr.by_horizon.map((h) => (
                      <div
                        key={h.horizon_trading_days}
                        className="flex items-center gap-2 font-mono text-[11px]"
                      >
                        <span className="w-9 shrink-0 text-muted">{h.horizon_trading_days}d</span>
                        <div className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-edge">
                          <div
                            className={`h-full rounded-full ${h.hit_rate >= 0.5 ? "bg-up" : "bg-down"}`}
                            style={{ width: `${Math.round(h.hit_rate * 100)}%` }}
                          />
                        </div>
                        <span className="w-16 shrink-0 text-right text-ink">
                          {(h.hit_rate * 100).toFixed(0)}% (n={h.evaluated})
                        </span>
                      </div>
                    ))}
                  </div>
                  <div className="mt-0.5 text-[10px] leading-snug text-muted/80">
                    1-day is near-random; real edge shows up at 5–20 days.
                  </div>
                </div>
              )}
              {tr.calibration.length > 0 && (
                <div className="mt-1.5 flex flex-col gap-1">
                  {tr.calibration.map((b) => (
                    <div key={b.bucket} className="flex items-center gap-2 font-mono text-[11px]">
                      <span className="w-14 shrink-0 text-muted">{b.bucket}</span>
                      <div className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-edge">
                        <div
                          className="h-full rounded-full bg-accent"
                          style={{ width: `${Math.round(b.hit_rate * 100)}%` }}
                        />
                      </div>
                      <span className="w-16 shrink-0 text-right text-ink">
                        {(b.hit_rate * 100).toFixed(0)}% (n={b.n})
                      </span>
                    </div>
                  ))}
                </div>
              )}
              {tr.recent.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {tr.recent.slice(0, 6).map((r, i) => (
                    <span
                      key={`${r.ticker}-${i}`}
                      className={`rounded bg-bg px-1.5 py-0.5 font-mono text-[10px] ${
                        r.correct ? "text-up" : "text-down"
                      }`}
                      title={`${r.date} · called ${r.direction} @ ${(r.confidence * 100).toFixed(0)}% · realized ${r.realized_pct > 0 ? "+" : ""}${r.realized_pct.toFixed(2)}%`}
                    >
                      {r.ticker} {r.correct ? "✓" : "✗"}
                    </span>
                  ))}
                </div>
              )}
            </>
          ) : (
            <span className="text-muted">
              {tr.signals_logged > 0
                ? `${tr.signals_logged} calls logged — scoring starts once they're ${tr.horizon_trading_days}+ trading days old.`
                : "No calls logged yet — the scoreboard fills as live alerts fire."}
            </span>
          )}
          <div className="mt-1 text-[10px] leading-snug text-muted/80">{tr.note}</div>
        </Card>
      )}

      {/* Phase 5: the daily prediction ledger + "grade yesterday's calls" */}
      <DailyLedger />

      {/* Storage transparency — local, bounded, private */}
      {storage && (
        <Card title="Storage — local & bounded">
          <div className="flex items-baseline gap-3">
            <span>
              app data <b>{storage.usage.runtime_human}</b>
              <span className="text-muted"> (auto-capped)</span>
            </span>
            <span className="text-muted">models {storage.model_cache.human} · one-time</span>
          </div>
          <div className="mt-1 text-[10px] leading-snug text-muted/80">
            Everything runs on your machine — nothing leaves it. Runtime data is capped at{" "}
            {storage.retention.max_records.toLocaleString()} calls
            {storage.retention.retention_days ? ` / ${storage.retention.retention_days} days` : ""}, so
            it stays small no matter how long it runs.
          </div>
        </Card>
      )}

      {signalsExportUrl() && (
        <a
          href={signalsExportUrl("csv") ?? undefined}
          download
          className="rounded-md border border-edge bg-panel2 px-2.5 py-1.5 text-center text-[11px] font-semibold text-accent transition-colors hover:bg-edge"
          title="Download every logged call + its real outcome — verify the engine in your own backtests"
        >
          ⬇ Export signals (CSV) — for your own backtests
        </a>
      )}

      <p className="mt-auto pt-2 text-[10px] leading-snug text-muted/70">
        Every number is reproducible via the backend scripts (train_stance_binary, eval_abstain,
        train_meta_labeler, cross_event_study, build_ripple_graph). Honest, time-split where
        applicable. Not investment advice.
      </p>
    </aside>
  );
}
