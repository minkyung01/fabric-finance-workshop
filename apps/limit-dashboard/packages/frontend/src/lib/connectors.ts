import type { ConnectorConfigs, ConnectorsRuntime } from '@microsoft/rayfin-connectors';

import { connectorConfig as limitsConfig, type LimitsSchema } from '../../../../rayfin/connectors/limits/schema';

// 커넥터 이름 limits는 rayfin.yml의 name, 아래 두 키, 앱 코드의 client.connectors.limits에서 모두 같아야 합니다.
export type AppConnectorsSchema = { limits: LimitsSchema };

export const connectorConfigs = { limits: limitsConfig } satisfies ConnectorConfigs<AppConnectorsSchema>;

// fabric-sqlanalytics 결과는 JSON으로 오므로 클라이언트 쪽 런타임이 필요 없습니다.
export const connectorRuntimes: ConnectorsRuntime = {};
