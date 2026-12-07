import { getRayfinClient } from '@/lib/rayfin-client';

// 화면에 쓰는 열만 고른 행 타입입니다. 날짜는 YYYY-MM-DD 문자열, 값이 없으면 빈 문자열로 맞춥니다.
export type LimitRow = {
  baseDate: string;
  fundCode: string;
  fundName: string;
  targetType: string;
  targetId: string;
  targetName: string;
  weightPct: number;
  limitPct: number;
  status: string;
  breachSince: string;
  cureDeadline: string;
};

export type OptionRow = {
  fundCode: string;
  optionId: string;
  optionName: string;
  estCostKrw: number;
  doneDate: string;
  cureDeadline: string;
  targetName: string;
  afterTargetWeightPct: number;
  curesLimits: boolean;
  meetsDeadline: boolean;
  costRank: number | null;
};

export type EventRow = {
  eventId: string;
  fundName: string;
  targetName: string;
  weightPct: number;
  limitPct: number;
  cureDeadline: string;
  recommendedOptionId: string;
  recommendedOptionName: string;
  optionCostKrw: number | null;
  expectedWeightPct: number | null;
  status: string;
};

export type DashboardData = {
  baseDate: string;
  checks: LimitRow[];
  options: OptionRow[];
  events: EventRow[];
};

// SQL 분석 엔드포인트의 date·datetime2 열은 Date 또는 ISO 문자열로 올 수 있습니다.
function day(value: Date | string | null | undefined): string {
  if (!value) return '';
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? '' : value.toISOString().slice(0, 10);
  return String(value).slice(0, 10);
}

function num(value: number | string | null | undefined): number {
  return value === null || value === undefined || value === '' ? Number.NaN : Number(value);
}

function maybeNum(value: number | string | null | undefined): number | null {
  const n = num(value);
  return Number.isNaN(n) ? null : n;
}

/** lh_am의 ops.limit_check, ops.option_eval, ops.risk_event를 한 번에 읽습니다. */
export async function loadDashboard(): Promise<DashboardData> {
  const { limits } = (await getRayfinClient()).connectors;
  const [checks, options, events] = await Promise.all([
    limits.LimitCheck.select([
      'baseDate', 'fundCode', 'fundName', 'targetType', 'targetId', 'targetName',
      'weightPct', 'limitPct', 'status', 'breachSince', 'cureDeadline',
    ]).first(1000).execute(),
    limits.OptionEval.select([
      'fundCode', 'optionId', 'optionName', 'estCostKrw', 'doneDate', 'cureDeadline', 'targetName',
      'afterTargetWeightPct', 'curesLimits', 'meetsDeadline', 'costRank',
    ]).orderBy({ estCostKrw: 'asc' }).first(1000).execute(),
    limits.RiskEvent.select([
      'eventId', 'fundName', 'targetName', 'weightPct', 'limitPct', 'cureDeadline',
      'recommendedOptionId', 'recommendedOptionName', 'optionCostKrw', 'expectedWeightPct', 'status',
    ]).orderBy({ eventId: 'desc' }).first(100).execute(),
  ]);

  const limitRows: LimitRow[] = checks.map((r) => ({
    baseDate: day(r.baseDate),
    fundCode: r.fundCode ?? '',
    fundName: r.fundName ?? '',
    targetType: r.targetType ?? '',
    targetId: r.targetId ?? '',
    targetName: r.targetName ?? '',
    weightPct: num(r.weightPct),
    limitPct: num(r.limitPct),
    status: r.status ?? '',
    breachSince: day(r.breachSince),
    cureDeadline: day(r.cureDeadline),
  }));

  return {
    baseDate: limitRows.map((r) => r.baseDate).sort().at(-1) ?? '',
    checks: limitRows,
    options: options.map((r) => ({
      fundCode: r.fundCode ?? '',
      optionId: r.optionId ?? '',
      optionName: r.optionName ?? '',
      estCostKrw: num(r.estCostKrw),
      doneDate: day(r.doneDate),
      cureDeadline: day(r.cureDeadline),
      targetName: r.targetName ?? '',
      afterTargetWeightPct: num(r.afterTargetWeightPct),
      curesLimits: Boolean(r.curesLimits),
      meetsDeadline: Boolean(r.meetsDeadline),
      costRank: maybeNum(r.costRank),
    })),
    events: events.map((r) => ({
      eventId: r.eventId ?? '',
      fundName: r.fundName ?? '',
      targetName: r.targetName ?? '',
      weightPct: num(r.weightPct),
      limitPct: num(r.limitPct),
      cureDeadline: day(r.cureDeadline),
      recommendedOptionId: r.recommendedOptionId ?? '',
      recommendedOptionName: r.recommendedOptionName ?? '',
      optionCostKrw: maybeNum(r.optionCostKrw),
      expectedWeightPct: maybeNum(r.expectedWeightPct),
      status: r.status ?? '',
    })),
  };
}
