// API 로그 데이터 타입
export interface ApiLog {
  id: string;
  timestamp: string;
  method: string;
  url: string;
  status: number;
  response_time: number;
}

// WebSocket 메시지 타입
export interface WebSocketMessage {
  url: string;
  method: string;
  status: number;
  response_time: number;
  timestamp?: string;
}

// 통계 데이터 타입
export interface Stats {
  totalRequests: number;
  avgResponseTime: number;
  successRate: number;
  errorCount: number;
}

// 연결 상태 타입
export type ConnectionStatus = 'connected' | 'disconnected' | 'connecting';