import { entity, boolean, date, decimal, int, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

// lh_am의 ops.option_eval(03_risk_event가 씀). 리밸런싱안마다 한도 해소 여부와 비용 순위가 들어 있습니다.
@role('authenticated', ['read'])
@entity()
export class OptionEval extends Source({ schema: 'ops', table: 'option_eval', primaryKey: [] }) {
  @date({ optional: true, column: 'base_date' }) baseDate?: Date;
  @text({ optional: true, column: 'fund_code' }) fundCode?: string;
  @text({ optional: true, column: 'option_id' }) optionId?: string;
  @text({ optional: true, column: 'option_name' }) optionName?: string;
  @text({ optional: true }) method?: string;
  @text({ optional: true, column: 'sec_id' }) secId?: string;
  @int({ optional: true, column: 'sell_qty' }) sellQty?: number;
  @decimal({ optional: true, column: 'sell_amount_krw' }) sellAmountKrw?: number;
  @int({ optional: true, column: 'est_cost_krw' }) estCostKrw?: number;
  @int({ optional: true, column: 'days_to_complete' }) daysToComplete?: number;
  @date({ optional: true, column: 'done_date' }) doneDate?: Date;
  @date({ optional: true, column: 'cure_deadline' }) cureDeadline?: Date;
  @text({ optional: true, column: 'target_id' }) targetId?: string;
  @text({ optional: true, column: 'target_name' }) targetName?: string;
  @decimal({ optional: true, column: 'after_target_weight_pct' }) afterTargetWeightPct?: number;
  @boolean({ optional: true, column: 'cures_limits' }) curesLimits?: boolean;
  @boolean({ optional: true, column: 'meets_deadline' }) meetsDeadline?: boolean;
  @boolean({ optional: true }) feasible?: boolean;
  @int({ optional: true, column: 'cost_rank' }) costRank?: number;
}
