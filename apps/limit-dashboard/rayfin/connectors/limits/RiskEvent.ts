import { entity, date, decimal, int, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

// lh_am의 ops.risk_event(03_risk_event가 만들고 nb_apply_decision이 상태를 바꿈).
@role('authenticated', ['read'])
@entity()
export class RiskEvent extends Source({ schema: 'ops', table: 'risk_event', primaryKey: [] }) {
  @text({ optional: true, column: 'event_id' }) eventId?: string;
  @date({ optional: true, column: 'base_date' }) baseDate?: Date;
  @text({ optional: true, column: 'fund_code' }) fundCode?: string;
  @text({ optional: true, column: 'fund_name' }) fundName?: string;
  @text({ optional: true, column: 'risk_reason' }) riskReason?: string;
  @text({ optional: true, column: 'rule_id' }) ruleId?: string;
  @text({ optional: true, column: 'target_type' }) targetType?: string;
  @text({ optional: true, column: 'target_id' }) targetId?: string;
  @text({ optional: true, column: 'target_name' }) targetName?: string;
  @decimal({ optional: true, column: 'weight_pct' }) weightPct?: number;
  @decimal({ optional: true, column: 'limit_pct' }) limitPct?: number;
  @date({ optional: true, column: 'breach_since' }) breachSince?: Date;
  @date({ optional: true, column: 'cure_deadline' }) cureDeadline?: Date;
  @text({ optional: true, column: 'recommended_option_id' }) recommendedOptionId?: string;
  @text({ optional: true, column: 'recommended_option_name' }) recommendedOptionName?: string;
  @int({ optional: true, column: 'option_cost_krw' }) optionCostKrw?: number;
  @decimal({ optional: true, column: 'expected_weight_pct' }) expectedWeightPct?: number;
  @text({ optional: true }) status?: string;
  @date({ optional: true, column: 'created_at' }) createdAt?: Date;
}
