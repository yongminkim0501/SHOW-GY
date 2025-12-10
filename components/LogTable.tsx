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
  if (status >= 200 && status < 300) return 'bg-teal-100 text-teal-700 border-teal-200';
  if (status >= 300 && status < 400) return 'bg-blue-100 text-blue-700 border-blue-200';
  if (status >= 400 && status < 500) return 'bg-yellow-100 text-yellow-700 border-yellow-200';
  return 'bg-red-100 text-red-700 border-red-200';
}

function getMethodColor(method: string): string {
  switch (method.toUpperCase()) {
    case 'GET':
      return 'bg-blue-100 text-blue-700 border-blue-200';
    case 'POST':
      return 'bg-teal-100 text-teal-700 border-teal-200';
    case 'PUT':
      return 'bg-orange-100 text-orange-700 border-orange-200';
    case 'DELETE':
      return 'bg-red-100 text-red-700 border-red-200';
    case 'PATCH':
      return 'bg-purple-100 text-purple-700 border-purple-200';
    default:
      return 'bg-gray-100 text-gray-700 border-gray-200';
  }
}

export function LogTable({ logs }: LogTableProps) {
  return (
    <Card className="bg-white border border-gray-200 shadow-sm">
      <CardHeader>
        <CardTitle className="text-lg font-semibold text-gray-700">Request Logs</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="rounded-md border border-gray-200">
          <Table>
            <TableHeader>
              <TableRow className="bg-gray-50">
                <TableHead className="w-[180px] text-gray-600 font-medium">Time</TableHead>
                <TableHead className="w-[100px] text-gray-600 font-medium">Method</TableHead>
                <TableHead className="text-gray-600 font-medium">URL</TableHead>
                <TableHead className="w-[100px] text-gray-600 font-medium">Status</TableHead>
                <TableHead className="w-[120px] text-right text-gray-600 font-medium">Response Time</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {logs.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={5} className="text-center text-gray-400 h-32">
                    대기 중... API 요청이 들어오면 여기에 표시됩니다.
                  </TableCell>
                </TableRow>
              ) : (
                logs.map((log) => (
                  <TableRow key={log.id} className="hover:bg-gray-50">
                    <TableCell className="font-mono text-xs text-gray-600">
                      {new Date(log.timestamp).toLocaleTimeString('ko-KR')}
                    </TableCell>
                    <TableCell>
                      <Badge className={`${getMethodColor(log.method)} border font-medium`}>
                        {log.method}
                      </Badge>
                    </TableCell>
                    <TableCell className="font-mono text-sm text-gray-700">
                      {log.url}
                    </TableCell>
                    <TableCell>
                      <Badge className={`${getStatusColor(log.status)} border font-medium`}>
                        {log.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right font-mono text-sm text-gray-700">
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