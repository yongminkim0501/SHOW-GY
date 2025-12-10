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
      title: 'Total Requests',
      value: totalRequests,
      icon: Activity,
      color: 'text-teal-500',
    },
    {
      title: 'Avg Response Time',
      value: `${avgResponseTime.toFixed(0)}ms`,
      icon: Clock,
      color: 'text-teal-500',
    },
    {
      title: 'Success Rate',
      value: `${successRate.toFixed(1)}%`,
      icon: CheckCircle,
      color: 'text-teal-500',
    },
    {
      title: 'Error Count',
      value: errorCount,
      icon: XCircle,
      color: 'text-red-400',
    },
  ];

  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
      {stats.map((stat) => {
        const Icon = stat.icon;
        return (
          <Card 
            key={stat.title}
            className="bg-white border border-gray-200 shadow-sm"
          >
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                {stat.title}
              </CardTitle>
              <Icon className={`h-5 w-5 ${stat.color}`} />
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold text-gray-800">{stat.value}</div>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}