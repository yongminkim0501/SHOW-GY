'use client';

import { useState } from 'react';
import { MonitorDashboard } from '@/components/MonitorDashboard';
import { GrafanaDashboard } from '@/components/GrafanaDashboard';
import { ChatbotAnalytics } from '@/components/ChatbotAnalytics';
import { SystemConfig } from '@/components/SystemConfig';

type Tab = 'api' | 'infra' | 'chatbot' | 'config';

export default function Home() {
  const [activeTab, setActiveTab] = useState<Tab>('api');

  const tabs: { key: Tab; label: string }[] = [
    { key: 'api', label: 'API 모니터링' },
    { key: 'infra', label: '인프라 (Grafana)' },
    { key: 'chatbot', label: '챗봇 분석' },
    { key: 'config', label: '프롬프트/모델 설정' },
  ];

  return (
    <div className="min-h-screen bg-gray-50">
      <nav className="bg-white border-b border-gray-200 px-8 py-3">
        <div className="flex items-center justify-between">
          <h1 className="text-lg font-semibold text-gray-800">SHOW-GY Admin</h1>
          <div className="flex gap-1">
            {tabs.map((tab) => (
              <button
                key={tab.key}
                onClick={() => setActiveTab(tab.key)}
                className={`px-4 py-2 text-sm rounded-md transition-colors ${
                  activeTab === tab.key
                    ? 'bg-gray-900 text-white'
                    : 'text-gray-600 hover:bg-gray-100'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>
      </nav>

      {activeTab === 'api' && <MonitorDashboard />}
      {activeTab === 'infra' && <GrafanaDashboard />}
      {activeTab === 'chatbot' && <ChatbotAnalytics />}
      {activeTab === 'config' && <SystemConfig />}
    </div>
  );
}
