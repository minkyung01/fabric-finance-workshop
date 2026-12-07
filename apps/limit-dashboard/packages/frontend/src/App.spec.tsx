import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { loadDashboard, type DashboardData, type EventRow, type LimitRow, type OptionRow } from '@/lib/limits-data';

vi.mock('@/lib/limits-data', () => ({ loadDashboard: vi.fn() }));

const FUNDS: Record<string, string> = { BDST01: 'Contoso 단기채권 펀드', MXBL01: 'Contoso 밸런스혼합 펀드' };

function check(
  fundCode: string,
  targetType: string,
  targetId: string,
  targetName: string,
  weightPct: number,
  limitPct: number,
  status: string
): LimitRow {
  const breached = status === '초과';
  return {
    baseDate: '2026-11-13',
    fundCode,
    fundName: FUNDS[fundCode],
    targetType,
    targetId,
    targetName,
    weightPct,
    limitPct,
    status,
    breachSince: breached ? '2026-11-10' : '',
    cureDeadline: breached ? '2026-11-20' : '',
  };
}

function option(
  optionId: string,
  optionName: string,
  estCostKrw: number,
  doneDate: string,
  afterTargetWeightPct: number,
  curesLimits: boolean,
  meetsDeadline: boolean,
  costRank: number | null
): OptionRow {
  return {
    fundCode: 'BDST01',
    optionId,
    optionName,
    estCostKrw,
    doneDate,
    cureDeadline: '2026-11-20',
    targetName: 'Tailspin건설',
    afterTargetWeightPct,
    curesLimits,
    meetsDeadline,
    costRank,
  };
}

function event(status: string): EventRow {
  return {
    eventId: 'LIM-BDST01-20261113',
    fundName: 'Contoso 단기채권 펀드',
    targetName: 'Tailspin건설',
    weightPct: 4.29,
    limitPct: 3,
    cureDeadline: '2026-11-20',
    recommendedOptionId: 'OPT-S4',
    recommendedOptionName: 'Alpine제삼차 PF-ABSTB 전량 매도(주관 증권사 중개)',
    optionCostKrw: 3_480_000,
    expectedWeightPct: 2.84,
    status,
  };
}

// 03_risk_event 직후(승인 전)와 nb_apply_decision 직후(승인 뒤)의 핵심 행입니다.
const before: DashboardData = {
  baseDate: '2026-11-13',
  checks: [
    check('BDST01', '실질 차주', 'ISS-301', 'Tailspin건설', 4.29, 3, '초과'),
    check('BDST01', '실질 차주', 'ISS-302', 'Wingtip건설', 4.65, 5, '주의'),
    check('MXBL01', '실질 차주', 'ISS-301', 'Tailspin건설', 2.86, 3, '주의'),
    check('MXBL01', '종목', 'SEC-1011', 'Fabrikam전자 보통주', 7.99, 10, '정상'),
    check('BDST01', '종목', 'SEC-8031', 'Alpine제삼차 PF-ABSTB', 1.45, 10, '정상'),
  ],
  options: [
    option('OPT-S1', 'Alpine제일차 PF-ABCP 만기 상환 대기', 0, '2026-11-27', 2.38, true, false, null),
    option('OPT-S2', 'Alpine제이차 PF-ABCP 전량 매도', 961_000, '2026-11-16', 4.29, false, true, null),
    option('OPT-S3', 'Tailspin건설 제7회 무보증사채 전량 매도', 1_869_000, '2026-11-17', 3.35, false, true, null),
    option('OPT-S4', 'Alpine제삼차 PF-ABSTB 전량 매도(주관 증권사 중개)', 3_480_000, '2026-11-18', 2.84, true, true, 1),
    option('OPT-S5', 'Alpine제일차 PF-ABCP 전량 긴급 매도', 7_604_000, '2026-11-16', 2.39, true, true, 2),
  ],
  events: [event('open')],
};

const after: DashboardData = {
  ...before,
  checks: [check('BDST01', '실질 차주', 'ISS-301', 'Tailspin건설', 2.84, 3, '주의'), ...before.checks.slice(1, 4)],
  events: [event('resolved')],
};

describe('투자 한도 대시보드', () => {
  beforeEach(() => {
    vi.mocked(loadDashboard).mockReset();
  });

  it('승인 전 한도 초과, 추천 리밸런싱안, 열린 이벤트를 보여 줍니다', async () => {
    vi.mocked(loadDashboard).mockResolvedValueOnce(before);
    render(<App />);
    expect(screen.getByRole('heading', { name: '투자 한도 대시보드' })).toBeVisible();

    const summary = await screen.findByRole('region', { name: '요약' });
    expect(within(summary).getByRole('group', { name: '기준일' })).toHaveTextContent('2026-11-13');
    expect(within(summary).getByRole('group', { name: '점검 대상' })).toHaveTextContent('5건');
    expect(within(summary).getByRole('group', { name: '초과' })).toHaveTextContent('1건');
    expect(within(summary).getByRole('group', { name: '주의' })).toHaveTextContent('2건');

    const rows = within(screen.getByRole('region', { name: '주의·초과 대상' })).getAllByRole('row');
    expect(rows).toHaveLength(4);
    expect(rows[1]).toHaveTextContent('Contoso 단기채권 펀드 (BDST01)');
    expect(rows[1]).toHaveTextContent('실질 차주 Tailspin건설');
    expect(rows[1]).toHaveTextContent('4.29% / 3.00%');
    expect(rows[1]).toHaveTextContent('초과');
    expect(rows[1]).toHaveTextContent('2026-11-20');

    const options = screen.getByRole('region', { name: '리밸런싱안 비교' });
    expect(within(options).getByRole('row', { name: /OPT-S4/ })).toHaveTextContent('3,480,000원');
    expect(within(options).getByRole('row', { name: /OPT-S4/ })).toHaveTextContent('추천(비용 1순위)');
    expect(within(options).getByRole('row', { name: /OPT-S1/ })).toHaveTextContent('해소 기한 2026-11-20 넘김');
    expect(within(options).getByRole('row', { name: /OPT-S2/ })).toHaveTextContent('한도 미해소');

    const events = screen.getByRole('region', { name: '위험 이벤트' });
    expect(within(events).getByText('열림')).toBeVisible();
    expect(events).toHaveTextContent('4.29% → 2.84%');
  });

  it('읽기에 실패하면 오류를 알립니다', async () => {
    vi.mocked(loadDashboard).mockRejectedValueOnce(new Error('connector limits is not deployed'));
    render(<App />);
    expect(await screen.findByRole('alert')).toHaveTextContent('connector limits is not deployed');
  });

  it('새로 고침하면 승인을 반영한 뒤의 상태를 다시 읽습니다', async () => {
    vi.mocked(loadDashboard).mockResolvedValueOnce(before).mockResolvedValueOnce(after);
    render(<App />);
    expect(await screen.findByText('열림')).toBeVisible();

    await act(async () => fireEvent.click(screen.getByRole('button', { name: '새로 고침' })));

    expect(await within(screen.getByRole('region', { name: '위험 이벤트' })).findByText('해소됨')).toBeVisible();
    expect(screen.getByRole('group', { name: '초과' })).toHaveTextContent('0건');
    expect(screen.getByRole('group', { name: '주의' })).toHaveTextContent('3건');
    expect(loadDashboard).toHaveBeenCalledTimes(2);
  });
});
