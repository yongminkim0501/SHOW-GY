'use client';

import { useWebSocket } from '@/hooks/useWebSocket';
import { StatsCards } from '@/components/StatsCards';
import { LogTable } from '@/components/LogTable';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { RefreshCw, Trash2, Wifi, WifiOff } from 'lucide-react';

export function MonitorDashboard() {
  const { logs, connectionStatus, connect, disconnect, clearLogs } = useWebSocket();

  const isConnected = connectionStatus === 'connected';
  const isConnecting = connectionStatus === 'connecting';

  return (
    <div className="min-h-screen bg-background">
      <div className="container mx-auto p-6 space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold tracking-tight">API 모니터링 대시보드</h1>
            <p className="text-muted-foreground mt-1">
              실시간 API 호출 로그 및 통계
            </p>
          </div>
          
          <div className="flex items-center gap-3">
            <Badge
              variant={isConnected ? 'default' : 'secondary'}
              className="flex items-center gap-2"
            >
              {isConnected ? (
                <>
                  <Wifi className="h-3 w-3" />
                  연결됨
                </>
              ) : isConnecting ? (
                <>
                  <RefreshCw className="h-3 w-3 animate-spin" />
                  연결 중...
                </>
              ) : (
                <>
                  <WifiOff className="h-3 w-3" />
                  연결 끊김
                </>
              )}
            </Badge>

            <Button
              variant="outline"
              size="sm"
              onClick={isConnected ? disconnect : connect}
            >
              {isConnected ? '연결 해제' : '재연결'}
            </Button>
            
            <Button
              variant="outline"
              size="sm"
              onClick={clearLogs}
              disabled={logs.length === 0}
            >
              <Trash2 className="h-4 w-4 mr-2" />
              로그 초기화
            </Button>
          </div>
        </div>

        <StatsCards logs={logs} />
        <LogTable logs={logs} />
      </div>
    </div>
  );
}
