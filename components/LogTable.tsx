'use client';

import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { ApiLog } from '@/types/monitoring';

interface LogTableProps {
  logs: ApiLog[];
}

function getStatusColor(status: number): string {
  if (status >= 200 && status < 300) return 'bg-green-500';
  if (status >= 300 && status < 400) return 'bg-blue-500';
  if (status >= 400 && status < 500) return 'bg-yellow-500';
  return 'bg-red-500';
}

function getMethodColor(method: string): string {
  switch (method.toUpperCase()) {
    case 'GET':
      return 'bg-blue-500';
    case 'POST':
      return 'bg-green-500';
    case 'PUT':
      return 'bg-yellow-500';
    case 'DELETE':
      return 'bg-red-500';
    case 'PATCH':
      return 'bg-purple-500';
    default:
      return 'bg-gray-500';
  }
}

export function LogTable({ logs }: LogTableProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>실시간 API 로그</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-[180px]">시간</TableHead>
                <TableHead className="w-[100px]">메서드</TableHead>
                <TableHead>URL</TableHead>
                <TableHead className="w-[100px]">상태</TableHead>
                <TableHead className="w-[120px] text-right">응답시간</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {logs.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={5} className="text-center text-muted-foreground h-24">
                    대기 중... API 요청이 들어오면 여기에 표시됩니다.
                  </TableCell>
                </TableRow>
              ) : (
                logs.map((log) => (
                  <TableRow key={log.id}>
                    <TableCell className="font-mono text-xs">
                      {new Date(log.timestamp).toLocaleTimeString('ko-KR')}
                    </TableCell>
                    <TableCell>
                      <Badge className={getMethodColor(log.method)}>
                        {log.method}
                      </Badge>
                    </TableCell>
                    <TableCell className="font-mono text-sm">
                      {log.url}
                    </TableCell>
                    <TableCell>
                      <Badge className={getStatusColor(log.status)}>
                        {log.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right font-mono text-sm">
                      {log.response_time.toFixed(2)}ms
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  );
}