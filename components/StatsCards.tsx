'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { ApiLog } from '@/types/monitoring';
import { Activity, CheckCircle, XCircle, Clock } from 'lucide-react';

interface StatsCardsProps {
  logs: ApiLog[];
}

export function StatsCards({ logs }: StatsCardsProps) {
  const totalRequests = logs.length;
  
  const successCount = logs.filter(log => log.status >= 200 && log.status < 300).length;
  const errorCount = logs.filter(log => log.status >= 400).length;
  const successRate = totalRequests > 0 ? (successCount / totalRequests) * 100 : 0;
  
  const avgResponseTime = totalRequests > 0
    ? logs.reduce((sum, log) => sum + log.response_time, 0) / totalRequests
    : 0;

  const stats = [
    {
      title: '총 요청 수',
      value: totalRequests,
      icon: Activity,
      color: 'text-blue-500',
    },
    {
      title: '평균 응답 시간',
      value: `${avgResponseTime.toFixed(0)}ms`,
      icon: Clock,
      color: 'text-purple-500',
    },
    {
      title: '성공률',
      value: `${successRate.toFixed(1)}%`,
      icon: CheckCircle,
      color: 'text-green-500',
    },
    {
      title: '에러 수',
      value: errorCount,
      icon: XCircle,
      color: 'text-red-500',
    },
  ];

  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
      {stats.map((stat) => {
        const Icon = stat.icon;
        return (
          <Card key={stat.title}>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">
                {stat.title}
              </CardTitle>
              <Icon className={`h-4 w-4 ${stat.color}`} />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{stat.value}</div>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}