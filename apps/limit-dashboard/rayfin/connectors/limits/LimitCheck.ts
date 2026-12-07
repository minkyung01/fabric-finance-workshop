import { entity, date, decimal, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

// lh_am의 ops.limit_check(01_ingest_validate가 씀). Lakehouse는 기본 키를 알려 주지 않으므로 키 없는 읽기 전용 엔터티입니다.
@role('authenticated', ['read'])
@entity()
export class LimitCheck extends Source({ schema: 'ops', table: 'limit_check', primaryKey: [] }) {
  @date({ optional: true, column: 'base_date' }) baseDate?: Date;
  @text({ optional: true, column: 'fund_code' }) fundCode?: string;
  @text({ optional: true, column: 'fund_name' }) fundName?: string;
  @text({ optional: true, column: 'target_type' }) targetType?: string;
  @text({ optional: true, column: 'target_id' }) targetId?: string;
  @text({ optional: true, column: 'target_name' }) targetName?: string;
  @decimal({ optional: true, column: 'market_value_krw' }) marketValueKrw?: number;
  @decimal({ optional: true, column: 'total_asset_krw' }) totalAssetKrw?: number;
  @decimal({ optional: true, column: 'weight_pct' }) weightPct?: number;
  @decimal({ optional: true, column: 'limit_pct' }) limitPct?: number;
  @text({ optional: true }) status?: string;
  @text({ optional: true, column: 'rule_id' }) ruleId?: string;
  @date({ optional: true, column: 'breach_since' }) breachSince?: Date;
  @date({ optional: true, column: 'cure_deadline' }) cureDeadline?: Date;
}
