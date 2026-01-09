import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { 
  Database, 
  CheckCircle2, 
  Clock, 
  TrendingUp,
  ArrowRight,
  Activity,
  Play,
  Loader2
} from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { metricsApi, approvalsApi, activityApi } from '@/lib/api';
import { formatRelativeTime, getStatusColor, getActionIcon } from '@/lib/utils';
import { useToast } from '@/components/ui/use-toast';
import type { Metric, ApprovalRequest, ActivityLog } from '@/types';
import { 
  BarChart, 
  Bar, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell
} from 'recharts';

const COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#6366f1', '#ec4899'];

export function OverviewPage() {
  const { toast } = useToast();
  const [metrics, setMetrics] = useState<Metric[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [activities, setActivities] = useState<ActivityLog[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRunningDemo, setIsRunningDemo] = useState(false);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const [metricsData, approvalsData, activitiesData] = await Promise.all([
        metricsApi.list(),
        approvalsApi.list('pending'),
        activityApi.list({ limit: 10 }),
      ]);
      setMetrics(metricsData);
      setApprovals(approvalsData);
      setActivities(activitiesData);
    } catch (error) {
      toast({
        variant: 'destructive',
        title: 'Failed to load data',
        description: 'Could not fetch dashboard data.',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const runDemoScenario = async () => {
    setIsRunningDemo(true);
    
    const steps = [
      { title: 'Creating draft metric...', delay: 800 },
      { title: 'Adding implementation logic...', delay: 800 },
      { title: 'Requesting certification...', delay: 800 },
      { title: 'Steward reviewing...', delay: 1000 },
      { title: 'Metric approved & certified! ✅', delay: 800 },
      { title: 'Metric in use by dashboards...', delay: 800 },
      { title: 'Creating v2 with improvements...', delay: 800 },
    ];

    for (const step of steps) {
      toast({
        title: 'Demo Scenario',
        description: step.title,
      });
      await new Promise(resolve => setTimeout(resolve, step.delay));
    }

    toast({
      title: 'Demo Complete',
      description: 'Full lifecycle demonstrated: Draft → Certified → v2 Evolution',
    });

    // Reload data
    await loadData();
    setIsRunningDemo(false);
  };

  // Calculate stats
  const totalMetrics = metrics.length;
  const certifiedMetrics = metrics.filter(m => m.status === 'certified').length;
  const draftMetrics = metrics.filter(m => m.status === 'draft').length;
  const pendingApprovals = approvals.length;

  // Domain distribution
  const domainCounts = metrics.reduce((acc, m) => {
    acc[m.domain] = (acc[m.domain] || 0) + 1;
    return acc;
  }, {} as Record<string, number>);

  const domainData = Object.entries(domainCounts)
    .map(([name, value]) => ({ name, value }))
    .sort((a, b) => b.value - a.value);

  // Status distribution for pie chart
  const statusData = [
    { name: 'Certified', value: certifiedMetrics },
    { name: 'Draft', value: draftMetrics },
    { name: 'Deprecated', value: metrics.filter(m => m.status === 'deprecated').length },
  ].filter(d => d.value > 0);

  if (isLoading) {
    return (
      <div className="flex h-[50vh] items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-stagger">
      {/* Header with Demo Button */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Overview</h1>
          <p className="text-muted-foreground">
            Your semantic layer at a glance
          </p>
        </div>
        <Button 
          onClick={runDemoScenario} 
          disabled={isRunningDemo}
          className="gap-2"
        >
          {isRunningDemo ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Play className="h-4 w-4" />
          )}
          Run Demo Scenario
        </Button>
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Total Metrics</CardTitle>
            <Database className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{totalMetrics}</div>
            <p className="text-xs text-muted-foreground">
              Across {Object.keys(domainCounts).length} domains
            </p>
          </CardContent>
        </Card>
        
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Certified</CardTitle>
            <CheckCircle2 className="h-4 w-4 text-emerald-500" />
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{certifiedMetrics}</div>
            <p className="text-xs text-muted-foreground">
              {totalMetrics > 0 ? Math.round((certifiedMetrics / totalMetrics) * 100) : 0}% of total
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">In Draft</CardTitle>
            <Clock className="h-4 w-4 text-amber-500" />
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{draftMetrics}</div>
            <p className="text-xs text-muted-foreground">
              Awaiting review
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Pending Approvals</CardTitle>
            <TrendingUp className="h-4 w-4 text-blue-500" />
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{pendingApprovals}</div>
            <Link 
              to="/approvals" 
              className="text-xs text-primary hover:underline flex items-center gap-1"
            >
              Review now <ArrowRight className="h-3 w-3" />
            </Link>
          </CardContent>
        </Card>
      </div>

      {/* Charts Row */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Domain Distribution */}
        <Card>
          <CardHeader>
            <CardTitle>Metrics by Domain</CardTitle>
            <CardDescription>Distribution across business domains</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={domainData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" horizontal={true} vertical={false} />
                <XAxis type="number" />
                <YAxis dataKey="name" type="category" width={100} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="value" fill="hsl(var(--primary))" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        {/* Status Distribution */}
        <Card>
          <CardHeader>
            <CardTitle>Status Distribution</CardTitle>
            <CardDescription>Metric lifecycle stages</CardDescription>
          </CardHeader>
          <CardContent className="flex items-center justify-center">
            <ResponsiveContainer width="100%" height={300}>
              <PieChart>
                <Pie
                  data={statusData}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={100}
                  paddingAngle={5}
                  dataKey="value"
                  label={({ name, value }) => `${name}: ${value}`}
                >
                  {statusData.map((_, index) => (
                    <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Activity Feed */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Activity className="h-5 w-5" />
              Recent Activity
            </CardTitle>
            <CardDescription>Latest changes in the registry</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          {activities.length === 0 ? (
            <p className="text-center text-muted-foreground py-8">
              No recent activity
            </p>
          ) : (
            <div className="space-y-4">
              {activities.map((activity) => (
                <div 
                  key={activity.id} 
                  className="flex items-start gap-4 p-3 rounded-xl hover:bg-muted/50 transition-colors"
                >
                  <div className="text-2xl">{getActionIcon(activity.action)}</div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium">{activity.summary}</p>
                    <div className="flex items-center gap-2 mt-1">
                      <span className="text-xs text-muted-foreground">
                        {activity.actor_name}
                      </span>
                      <span className="text-xs text-muted-foreground">•</span>
                      <span className="text-xs text-muted-foreground">
                        {formatRelativeTime(activity.ts)}
                      </span>
                    </div>
                  </div>
                  {activity.entity_name && (
                    <Badge variant="outline" className="flex-shrink-0">
                      {activity.entity_name}
                    </Badge>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Top Metrics */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle>Top Metrics</CardTitle>
            <CardDescription>Most recently updated certified metrics</CardDescription>
          </div>
          <Button variant="outline" asChild>
            <Link to="/metrics">View All</Link>
          </Button>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {metrics
              .filter(m => m.status === 'certified')
              .slice(0, 6)
              .map((metric) => (
                <Link 
                  key={metric.id} 
                  to={`/metrics/${metric.id}`}
                  className="group"
                >
                  <div className="p-4 rounded-xl border bg-card hover:shadow-md transition-all hover:border-primary/50">
                    <div className="flex items-start justify-between mb-2">
                      <h3 className="font-medium group-hover:text-primary transition-colors">
                        {metric.name}
                      </h3>
                      <Badge className={getStatusColor(metric.status)}>
                        {metric.status}
                      </Badge>
                    </div>
                    <p className="text-sm text-muted-foreground line-clamp-2 mb-2">
                      {metric.description}
                    </p>
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>{metric.domain}</span>
                      <span>v{metric.version}</span>
                    </div>
                  </div>
                </Link>
              ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
