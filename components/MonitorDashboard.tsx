'use client';

import { useWebSocket } from '@/hooks/useWebSocket';
import { StatsCards } from '@/components/StatsCards';
import { ResponseTimeChart } from '@/components/ResponseTimeChart';
import { LogTable } from '@/components/LogTable';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { RefreshCw, Trash2, Wifi, WifiOff } from 'lucide-react';

export function MonitorDashboard() {
  const { logs, connectionStatus, connect, disconnect, clearLogs } = useWebSocket();

  const isConnected = connectionStatus === 'connected';
  const isConnecting = connectionStatus === 'connecting';

  return (
    <div className="min-h-screen bg-gray-50">
      <div className="container mx-auto p-8 space-y-6">
        {/* 헤더 */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold text-gray-700">API Monitoring Dashboard</h1>
            <p className="text-gray-500 mt-1 text-sm">
              실시간 API 반응
            </p>
          </div>
          
          <div className="flex items-center gap-3">
            {/* 연결 상태 */}
            <Badge
              className={`px-4 py-1.5 rounded-md text-xs font-medium ${
                isConnected 
                  ? 'bg-teal-100 text-teal-700 border border-teal-200' 
                  : 'bg-gray-100 text-gray-600 border border-gray-200'
              }`}
            >
              {isConnected ? (
                <>
                  <Wifi className="h-3 w-3 mr-1.5" />
                  연결됨
                </>
              ) : isConnecting ? (
                <>
                  <RefreshCw className="h-3 w-3 mr-1.5 animate-spin" />
                  연결 중...
                </>
              ) : (
                <>
                  <WifiOff className="h-3 w-3 mr-1.5" />
                  연결 끊김
                </>
              )}
            </Badge>

            {/* 액션 버튼들 */}
            <Button
              className="bg-white hover:bg-gray-50 text-gray-700 border border-gray-200 shadow-sm"
              size="sm"
              onClick={isConnected ? disconnect : connect}
            >
              {isConnected ? '연결 해제' : '재연결'}
            </Button>
            
            <Button
              className="bg-white hover:bg-gray-50 text-gray-700 border border-gray-200 shadow-sm"
              size="sm"
              onClick={clearLogs}
              disabled={logs.length === 0}
            >
              <Trash2 className="h-4 w-4 mr-2" />
              초기화
            </Button>
          </div>
        </div>

        {/* 통계 카드 */}
        <StatsCards logs={logs} />

        {/* 차트 */}
        <ResponseTimeChart logs={logs} />

        {/* 로그 테이블 */}
        <LogTable logs={logs} />
      </div>
    </div>
  );
}