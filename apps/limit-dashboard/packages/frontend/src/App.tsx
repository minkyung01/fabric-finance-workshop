import { useEffect, useId, useState, type ReactNode } from 'react';
import { RefreshCw } from 'lucide-react';

import { loadDashboard, type DashboardData, type LimitRow, type OptionRow } from '@/lib/limits-data';
import { cn } from '@/lib/utils';

type LoadState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'ready'; data: DashboardData };

const STATUS_STYLE: Record<string, string> = {
  초과: 'bg-destructive text-destructive-foreground',
  주의: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
};
const EVENT_LABEL: Record<string, string> = { open: '열림', approved: '승인됨', resolved: '해소됨' };
const EVENT_STYLE: Record<string, string> = {
  open: 'bg-destructive text-destructive-foreground',
  approved: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  resolved: 'bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-200',
};
const won = new Intl.NumberFormat('ko-KR');

function pct(value: number | null) {
  return value === null || Number.isNaN(value) ? '–' : `${value.toFixed(2)}%`;
}

function krw(value: number | null) {
  return value === null || Number.isNaN(value) ? '–' : `${won.format(value)}원`;
}

// 초과를 먼저, 같은 상태에서는 한도 대비 비중이 큰 순서로 보여 줍니다.
function needsAttention(checks: LimitRow[]) {
  const order: Record<string, number> = { 초과: 0, 주의: 1 };
  return checks
    .filter((r) => r.status === '초과' || r.status === '주의')
    .sort((a, b) => order[a.status] - order[b.status] || b.weightPct / b.limitPct - a.weightPct / a.limitPct);
}

function verdict(o: OptionRow) {
  if (o.costRank === 1) return '추천(비용 1순위)';
  if (o.costRank !== null) return `가능(비용 ${o.costRank}순위)`;
  if (!o.curesLimits) return '한도 미해소';
  if (!o.meetsDeadline) return `해소 기한 ${o.cureDeadline} 넘김`;
  return '제외';
}

function Badge({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <span className={cn('inline-block rounded-full bg-muted px-2 py-0.5 text-xs font-medium', className)}>
      {children}
    </span>
  );
}

function Kpi({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div role="group" aria-label={label} className="rounded-xl border border-border bg-card p-4 text-card-foreground">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className={cn('mt-1 text-2xl font-semibold', tone)}>{value}</p>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="rounded-xl border border-border bg-card p-4 text-card-foreground">
      <h2 id={id} className="mb-3 text-base font-semibold">
        {title}
      </h2>
      <div className="overflow-x-auto">{children}</div>
    </section>
  );
}

// 막대 전체 길이는 한도의 1.5배이고, 세로선이 한도 위치입니다.
function WeightBar({ row }: { row: LimitRow }) {
  const scale = row.limitPct * 1.5;
  const width = scale > 0 ? Math.min(row.weightPct / scale, 1) * 100 : 0;
  return (
    <div className="relative h-2 w-28 shrink-0 rounded-full bg-muted" aria-hidden="true">
      <div
        className={cn('h-2 rounded-full', row.status === '초과' ? 'bg-destructive' : 'bg-amber-500')}
        style={{ width: `${width}%` }}
      />
      <div className="absolute -inset-y-1 w-px bg-foreground" style={{ left: `${100 / 1.5}%` }} />
    </div>
  );
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>;
}

function Dashboard({ data }: { data: DashboardData }) {
  if (data.checks.length === 0) {
    return <Empty>ops.limit_check에 행이 없습니다. 01_ingest_validate Notebook을 먼저 실행하세요.</Empty>;
  }
  const rows = needsAttention(data.checks);
  const count = (status: string) => data.checks.filter((r) => r.status === status).length;
  return (
    <>
      <section aria-label="요약" className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label="기준일" value={data.baseDate || '–'} />
        <Kpi label="점검 대상" value={`${data.checks.length}건`} />
        <Kpi label="초과" value={`${count('초과')}건`} tone="text-destructive" />
        <Kpi label="주의" value={`${count('주의')}건`} tone="text-amber-600 dark:text-amber-400" />
      </section>

      <Section title="주의·초과 대상">
        {rows.length === 0 ? (
          <Empty>모든 대상이 정상입니다.</Empty>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="text-muted-foreground">
              <tr>
                <th className="py-2 pr-4 font-medium">펀드</th>
                <th className="py-2 pr-4 font-medium">대상</th>
                <th className="py-2 pr-4 font-medium">비중 / 한도</th>
                <th className="py-2 pr-4 font-medium">상태</th>
                <th className="py-2 font-medium">해소 기한</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={`${r.fundCode}-${r.targetType}-${r.targetId}`} className="border-t border-border">
                  <td className="py-2 pr-4">
                    {r.fundName} <span className="text-muted-foreground">({r.fundCode})</span>
                  </td>
                  <td className="py-2 pr-4">
                    {r.targetType} {r.targetName}
                  </td>
                  <td className="py-2 pr-4">
                    <div className="flex items-center gap-2">
                      <WeightBar row={r} />
                      <span className="tabular-nums">
                        {pct(r.weightPct)} / {pct(r.limitPct)}
                      </span>
                    </div>
                  </td>
                  <td className="py-2 pr-4">
                    <Badge className={STATUS_STYLE[r.status]}>{r.status}</Badge>
                  </td>
                  <td className="py-2 tabular-nums">{r.cureDeadline || '–'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>

      <Section title="리밸런싱안 비교">
        {data.options.length === 0 ? (
          <Empty>평가한 리밸런싱안이 없습니다. 03_risk_event Notebook을 실행하면 채워집니다.</Empty>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="text-muted-foreground">
              <tr>
                <th className="py-2 pr-4 font-medium">안</th>
                <th className="py-2 pr-4 font-medium">리밸런싱안</th>
                <th className="py-2 pr-4 text-right font-medium">예상 비용</th>
                <th className="py-2 pr-4 font-medium">완료 예정일</th>
                <th className="py-2 pr-4 text-right font-medium">매도 후 비중</th>
                <th className="py-2 font-medium">판정</th>
              </tr>
            </thead>
            <tbody>
              {data.options.map((o) => (
                <tr
                  key={`${o.fundCode}-${o.optionId}`}
                  className={cn('border-t border-border', o.costRank === 1 && 'bg-primary/10 font-medium')}
                >
                  <td className="py-2 pr-4 font-mono">{o.optionId}</td>
                  <td className="py-2 pr-4">{o.optionName}</td>
                  <td className="py-2 pr-4 text-right tabular-nums">{krw(o.estCostKrw)}</td>
                  <td className="py-2 pr-4 tabular-nums">{o.doneDate || '–'}</td>
                  <td className="py-2 pr-4 text-right tabular-nums">
                    {o.targetName} {pct(o.afterTargetWeightPct)}
                  </td>
                  <td className="py-2">{verdict(o)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>

      <Section title="위험 이벤트">
        {data.events.length === 0 ? (
          <Empty>위험 이벤트가 없습니다.</Empty>
        ) : (
          <ul className="flex flex-col gap-3">
            {data.events.map((e) => (
              <li key={e.eventId} className="rounded-lg border border-border p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-sm">{e.eventId}</span>
                  <Badge className={EVENT_STYLE[e.status]}>{EVENT_LABEL[e.status] ?? e.status}</Badge>
                </div>
                <p className="mt-2 text-sm">
                  {e.fundName} · {e.targetName} {pct(e.weightPct)} → {pct(e.expectedWeightPct)} (한도 {pct(e.limitPct)}),
                  해소 기한 {e.cureDeadline || '–'}
                </p>
                <p className="text-sm text-muted-foreground">
                  추천안 {e.recommendedOptionId || '–'} {e.recommendedOptionName}, 예상 비용 {krw(e.optionCostKrw)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}

function App() {
  const [state, setState] = useState<LoadState>({ kind: 'loading' });
  const [refreshing, setRefreshing] = useState(true);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    loadDashboard()
      .then(
        (data) => {
          if (active) setState({ kind: 'ready', data });
        },
        (error: unknown) => {
          if (active) setState({ kind: 'error', message: error instanceof Error ? error.message : String(error) });
        }
      )
      .finally(() => {
        if (active) setRefreshing(false);
      });
    return () => {
      active = false;
    };
  }, [version]);

  function refresh() {
    setRefreshing(true);
    setVersion((v) => v + 1);
  }

  return (
    <main className="min-h-screen bg-background p-6 text-foreground">
      <div className="mx-auto flex max-w-6xl flex-col gap-6">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-sm text-muted-foreground">Contoso 자산운용 · lh_am</p>
            <h1 className="text-2xl font-semibold">투자 한도 대시보드</h1>
          </div>
          <button
            type="button"
            onClick={refresh}
            disabled={refreshing}
            className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm hover:bg-accent disabled:opacity-60"
          >
            <RefreshCw className={cn('size-4', refreshing && 'animate-spin')} aria-hidden="true" />
            새로 고침
          </button>
        </header>

        {state.kind === 'loading' && <Empty>Lakehouse에서 한도 점검 결과를 읽는 중입니다…</Empty>}
        {state.kind === 'error' && (
          <div role="alert" className="rounded-xl border border-destructive p-4 text-sm">
            <p className="font-semibold text-destructive">한도 데이터를 읽지 못했습니다.</p>
            <p className="mt-1 text-muted-foreground">{state.message}</p>
          </div>
        )}
        {state.kind === 'ready' && <Dashboard data={state.data} />}

        <footer className="text-xs text-muted-foreground">
          lh_am SQL 분석 엔드포인트의 ops.limit_check, ops.option_eval, ops.risk_event를 읽기 전용으로 읽습니다. 승인을
          반영한 뒤 새로 고침하면 바뀐 비중과 이벤트 상태가 보입니다.
        </footer>
      </div>
    </main>
  );
}

export default App;
