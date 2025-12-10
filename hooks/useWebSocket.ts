'use client';

import { useEffect, useState, useCallback, useRef } from 'react';
import { ApiLog, WebSocketMessage, ConnectionStatus } from '@/types/monitoring';

const WS_URL = 'ws://localhost:8000/admin/ws/monitor';
const RECONNECT_DELAY = 3000; // 3초 후 재연결

export function useWebSocket() {
  const [logs, setLogs] = useState<ApiLog[]>([]);
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>('disconnected');
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      return;
    }

    setConnectionStatus('connecting');
    
    try {
      const ws = new WebSocket(WS_URL);
      
      ws.onopen = () => {
        console.log('WebSocket 연결 성공');
        setConnectionStatus('connected');
        // 연결 유지를 위한 ping
        ws.send(JSON.stringify({ type: 'ping' }));
      };

      ws.onmessage = (event) => {
        try {
          const data: WebSocketMessage = JSON.parse(event.data);
          
          const newLog: ApiLog = {
            id: `${Date.now()}-${Math.random()}`,
            timestamp: data.timestamp || new Date().toISOString(),
            method: data.method,
            url: data.url,
            status: data.status,
            response_time: data.response_time,
          };

          setLogs((prev) => [newLog, ...prev].slice(0, 100)); // 최근 100개만 유지
        } catch (error) {
          console.error('메시지 파싱 오류:', error);
        }
      };

      ws.onerror = (error) => {
        console.error('WebSocket 오류:', error);
        setConnectionStatus('disconnected');
      };

      ws.onclose = () => {
        console.log('WebSocket 연결 종료');
        setConnectionStatus('disconnected');
        wsRef.current = null;
        
        // 자동 재연결
        reconnectTimeoutRef.current = setTimeout(() => {
          console.log('재연결 시도...');
          connect();
        }, RECONNECT_DELAY);
      };

      wsRef.current = ws;
    } catch (error) {
      console.error('WebSocket 연결 실패:', error);
      setConnectionStatus('disconnected');
    }
  }, []);

  const disconnect = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
    }
    
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    
    setConnectionStatus('disconnected');
  }, []);

  const clearLogs = useCallback(() => {
    setLogs([]);
  }, []);

  useEffect(() => {
    connect();

    return () => {
      disconnect();
    };
  }, [connect, disconnect]);

  return {
    logs,
    connectionStatus,
    connect,
    disconnect,
    clearLogs,
  };
}