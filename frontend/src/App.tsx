import { Routes, Route } from 'react-router-dom';
import { TooltipProvider } from '@/components/ui/tooltip';
import { Layout } from '@/components/layout/Layout';
import { LoginPage } from '@/pages/Login';
import { OverviewPage } from '@/pages/Overview';
import { MetricsPage } from '@/pages/Metrics';
import { MetricDetailPage } from '@/pages/MetricDetail';
import { ApprovalsPage } from '@/pages/Approvals';
import { AdminPage } from '@/pages/Admin';

function App() {
  return (
    <TooltipProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<Layout />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/metrics" element={<MetricsPage />} />
          <Route path="/metrics/:id" element={<MetricDetailPage />} />
          <Route path="/approvals" element={<ApprovalsPage />} />
          <Route path="/admin" element={<AdminPage />} />
        </Route>
      </Routes>
    </TooltipProvider>
  );
}

export default App;
