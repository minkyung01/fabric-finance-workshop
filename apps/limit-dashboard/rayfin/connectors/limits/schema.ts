import type { GraphQLBackedConnector } from '@microsoft/rayfin-connector-fabric-graphql';
import type { ConnectorConfig } from '@microsoft/rayfin-connectors';

import { LimitCheck } from './LimitCheck.js';
import { OptionEval } from './OptionEval.js';
import { RiskEvent } from './RiskEvent.js';

export { LimitCheck } from './LimitCheck.js';
export { OptionEval } from './OptionEval.js';
export { RiskEvent } from './RiskEvent.js';

// Lakehouse SQL 분석 엔드포인트는 읽기 전용이므로 operations는 read만 둡니다(rayfin.yml의 operations와 같아야 함).
export const connectorConfig = {
  connector: 'fabric-sqlanalytics',
  operations: ['read'],
  entities: { LimitCheck, OptionEval, RiskEvent },
} as const satisfies ConnectorConfig;

export type LimitsSchema = GraphQLBackedConnector<
  { LimitCheck: typeof LimitCheck; OptionEval: typeof OptionEval; RiskEvent: typeof RiskEvent },
  typeof connectorConfig
>;
