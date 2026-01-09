import { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { 
  ArrowLeft, 
  Edit2, 
  CheckCircle2, 
  XCircle,
  History,
  BarChart3,
  Network,
  Save,
  Loader2,
  Clock,
  User,
  GitBranch,
  Send
} from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Textarea } from '@/components/ui/textarea';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Separator } from '@/components/ui/separator';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { metricsApi, approvalsApi } from '@/lib/api';
import { formatDate, formatRelativeTime, getStatusColor, cn } from '@/lib/utils';
import { useToast } from '@/components/ui/use-toast';
import { useAuth } from '@/lib/auth';
import type { Metric, MetricVersion, UsageDaily, Impact } from '@/types';
import { 
  LineChart, 
  Line, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer 
} from 'recharts';

export function MetricDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { hasPermission } = useAuth();
  const { toast } = useToast();

  const [metric, setMetric] = useState<Metric | null>(null);
  const [versions, setVersions] = useState<MetricVersion[]>([]);
  const [usage, setUsage] = useState<UsageDaily[]>([]);
  const [impact, setImpact] = useState<Impact | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isEditing, setIsEditing] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [showVersionDialog, setShowVersionDialog] = useState(false);
  const [showApprovalDialog, setShowApprovalDialog] = useState(false);

  // Edit form state
  const [editForm, setEditForm] = useState({
    name: '',
    description: '',
    definition_text: '',
    logic_text: '',
  });

  // New version form
  const [versionForm, setVersionForm] = useState({
    change_summary: '',
    logic_text: '',
    definition_text: '',
  });

  // Approval request form
  const [approvalComment, setApprovalComment] = useState('');

  useEffect(() => {
    if (id) {
      loadMetric();
    }
  }, [id]);

  const loadMetric = async () => {
    if (!id) return;
    
    setIsLoading(true);
    try {
      const [metricData, versionsData, usageData, impactData] = await Promise.all([
        metricsApi.get(id),
        metricsApi.getVersions(id),
        metricsApi.getUsage(id),
        metricsApi.getImpact(id),
      ]);
      
      setMetric(metricData);
      setVersions(versionsData);
      setUsage(usageData);
      setImpact(impactData);
      
      setEditForm({
        name: metricData.name,
        description: metricData.description || '',
        definition_text: metricData.definition_text || '',
        logic_text: metricData.logic_text || '',
      });
      
      setVersionForm({
        change_summary: '',
        logic_text: metricData.logic_text || '',
        definition_text: metricData.definition_text || '',
      });
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to load metric',
        description: 'Could not fetch metric details.',
      });
      navigate('/metrics');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSave = async () => {
    if (!id || !metric) return;
    
    setIsSaving(true);
    try {
      await metricsApi.update(id, editForm);
      toast({
        title: 'Metric updated',
        description: 'Changes saved successfully.',
      });
      setIsEditing(false);
      loadMetric();
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to save',
        description: 'Could not update the metric.',
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleCertify = async () => {
    if (!id || !metric) return;
    
    setIsSaving(true);
    try {
      await metricsApi.update(id, { status: 'certified' });
      toast({
        title: 'Metric certified',
        description: `${metric.name} is now certified.`,
      });
      loadMetric();
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to certify',
        description: 'Could not certify the metric.',
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleDeprecate = async () => {
    if (!id || !metric) return;
    
    setIsSaving(true);
    try {
      await metricsApi.update(id, { status: 'deprecated' });
      toast({
        title: 'Metric deprecated',
        description: `${metric.name} has been deprecated.`,
      });
      loadMetric();
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to deprecate',
        description: 'Could not deprecate the metric.',
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleCreateVersion = async () => {
    if (!id || !metric) return;
    
    setIsSaving(true);
    try {
      await metricsApi.createVersion(id, versionForm);
      toast({
        title: 'Version created',
        description: `Version ${metric.version + 1} created successfully.`,
      });
      setShowVersionDialog(false);
      setVersionForm({
        change_summary: '',
        logic_text: metric.logic_text || '',
        definition_text: metric.definition_text || '',
      });
      loadMetric();
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to create version',
        description: 'Could not create new version.',
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleRequestApproval = async () => {
    if (!id || !metric) return;
    
    setIsSaving(true);
    try {
      await approvalsApi.create({
        metric_id: id,
        from_version: metric.version - 1 || 1,
        to_version: metric.version,
        comments: approvalComment,
      });
      toast({
        title: 'Approval requested',
        description: 'Your certification request has been submitted.',
      });
      setShowApprovalDialog(false);
      setApprovalComment('');
    } catch (error) {
      toast({
        variant: 'destructive',
        title: 'Failed to request approval',
        description: error instanceof Error ? error.message : 'Could not submit request.',
      });
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading || !metric) {
    return (
      <div className="flex h-[50vh] items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  const usageChartData = usage
    .slice()
    .reverse()
    .map(u => ({
      date: formatDate(u.date),
      queries: u.count,
    }));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div className="flex items-start gap-4">
          <Button variant="ghost" size="icon" onClick={() => navigate('/metrics')}>
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div>
            <div className="flex items-center gap-3 mb-1">
              <h1 className="text-3xl font-bold tracking-tight">{metric.name}</h1>
              <Badge className={cn("text-sm", getStatusColor(metric.status))}>
                {metric.status}
              </Badge>
              <Badge variant="outline" className="text-sm">
                v{metric.version}
              </Badge>
            </div>
            <p className="text-muted-foreground">{metric.domain}</p>
          </div>
        </div>
        
        <div className="flex items-center gap-2">
          {hasPermission('update_metrics') && !isEditing && (
            <Button variant="outline" onClick={() => setIsEditing(true)}>
              <Edit2 className="h-4 w-4 mr-2" />
              Edit
            </Button>
          )}
          
          {hasPermission('create_versions') && (
            <Button variant="outline" onClick={() => setShowVersionDialog(true)}>
              <GitBranch className="h-4 w-4 mr-2" />
              New Version
            </Button>
          )}
          
          {hasPermission('create_approvals') && metric.status === 'draft' && (
            <Button onClick={() => setShowApprovalDialog(true)}>
              <Send className="h-4 w-4 mr-2" />
              Request Certification
            </Button>
          )}
          
          {hasPermission('certify_metrics') && metric.status === 'draft' && (
            <Button onClick={handleCertify} disabled={isSaving}>
              <CheckCircle2 className="h-4 w-4 mr-2" />
              Certify
            </Button>
          )}
          
          {hasPermission('deprecate_metrics') && metric.status === 'certified' && (
            <Button variant="outline" onClick={handleDeprecate} disabled={isSaving}>
              <XCircle className="h-4 w-4 mr-2" />
              Deprecate
            </Button>
          )}
        </div>
      </div>

      {/* Meta info cards */}
      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-3">
              <User className="h-5 w-5 text-muted-foreground" />
              <div>
                <p className="text-sm text-muted-foreground">Owner</p>
                <p className="font-medium">{metric.owner_name}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-3">
              <User className="h-5 w-5 text-muted-foreground" />
              <div>
                <p className="text-sm text-muted-foreground">Steward</p>
                <p className="font-medium">{metric.steward_name || 'Not assigned'}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-3">
              <Clock className="h-5 w-5 text-muted-foreground" />
              <div>
                <p className="text-sm text-muted-foreground">Created</p>
                <p className="font-medium">{formatDate(metric.created_at)}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-3">
              <Clock className="h-5 w-5 text-muted-foreground" />
              <div>
                <p className="text-sm text-muted-foreground">Last Updated</p>
                <p className="font-medium">{formatRelativeTime(metric.updated_at)}</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Tabs */}
      <Tabs defaultValue="definition" className="space-y-4">
        <TabsList>
          <TabsTrigger value="definition">Definition</TabsTrigger>
          <TabsTrigger value="logic">Logic</TabsTrigger>
          <TabsTrigger value="versions" className="gap-2">
            <History className="h-4 w-4" />
            Versions ({versions.length})
          </TabsTrigger>
          <TabsTrigger value="usage" className="gap-2">
            <BarChart3 className="h-4 w-4" />
            Usage
          </TabsTrigger>
          <TabsTrigger value="impact" className="gap-2">
            <Network className="h-4 w-4" />
            Impact
          </TabsTrigger>
        </TabsList>

        <TabsContent value="definition">
          <Card>
            <CardHeader>
              <CardTitle>Business Definition</CardTitle>
              <CardDescription>
                How this metric should be understood and used
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              {isEditing ? (
                <>
                  <div className="space-y-2">
                    <Label>Name</Label>
                    <Input
                      value={editForm.name}
                      onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label>Description</Label>
                    <Textarea
                      value={editForm.description}
                      onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
                      rows={3}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label>Business Intent</Label>
                    <Textarea
                      value={editForm.definition_text}
                      onChange={(e) => setEditForm({ ...editForm, definition_text: e.target.value })}
                      rows={4}
                    />
                  </div>
                  <div className="flex gap-2">
                    <Button onClick={handleSave} disabled={isSaving}>
                      {isSaving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                      <Save className="h-4 w-4 mr-2" />
                      Save Changes
                    </Button>
                    <Button variant="outline" onClick={() => setIsEditing(false)}>
                      Cancel
                    </Button>
                  </div>
                </>
              ) : (
                <>
                  <div>
                    <h4 className="text-sm font-medium text-muted-foreground mb-2">Description</h4>
                    <p className="text-base">{metric.description || 'No description provided'}</p>
                  </div>
                  <Separator />
                  <div>
                    <h4 className="text-sm font-medium text-muted-foreground mb-2">Business Intent</h4>
                    <p className="text-base whitespace-pre-wrap">
                      {metric.definition_text || 'No business intent defined'}
                    </p>
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="logic">
          <Card>
            <CardHeader>
              <CardTitle>Implementation Logic</CardTitle>
              <CardDescription>
                SQL or YAML definition for computing this metric
              </CardDescription>
            </CardHeader>
            <CardContent>
              {isEditing ? (
                <div className="space-y-4">
                  <Textarea
                    value={editForm.logic_text}
                    onChange={(e) => setEditForm({ ...editForm, logic_text: e.target.value })}
                    rows={15}
                    className="font-mono text-sm"
                  />
                  <div className="flex gap-2">
                    <Button onClick={handleSave} disabled={isSaving}>
                      {isSaving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                      <Save className="h-4 w-4 mr-2" />
                      Save Changes
                    </Button>
                    <Button variant="outline" onClick={() => setIsEditing(false)}>
                      Cancel
                    </Button>
                  </div>
                </div>
              ) : (
                <pre className="bg-muted p-4 rounded-xl overflow-x-auto">
                  <code className="text-sm">{metric.logic_text || '-- No logic defined'}</code>
                </pre>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="versions">
          <Card>
            <CardHeader>
              <CardTitle>Version History</CardTitle>
              <CardDescription>
                Track changes to this metric over time
              </CardDescription>
            </CardHeader>
            <CardContent>
              {versions.length === 0 ? (
                <p className="text-center text-muted-foreground py-8">No version history</p>
              ) : (
                <div className="space-y-4">
                  {versions.map((version, index) => (
                    <div 
                      key={version.id}
                      className={cn(
                        "relative pl-6 pb-4",
                        index !== versions.length - 1 && "border-l-2 border-muted ml-2"
                      )}
                    >
                      <div className="absolute -left-2 top-0 h-4 w-4 rounded-full bg-primary" />
                      <div className="bg-muted/50 rounded-xl p-4">
                        <div className="flex items-start justify-between mb-2">
                          <div>
                            <span className="font-semibold">Version {version.version}</span>
                            <span className="text-muted-foreground mx-2">•</span>
                            <span className="text-sm text-muted-foreground">
                              {formatDate(version.created_at)}
                            </span>
                          </div>
                          <span className="text-sm text-muted-foreground">
                            {version.created_by_name}
                          </span>
                        </div>
                        <p className="text-sm mb-3">{version.change_summary}</p>
                        <details className="text-sm">
                          <summary className="cursor-pointer text-primary hover:underline">
                            View logic
                          </summary>
                          <pre className="mt-2 bg-background p-3 rounded-lg overflow-x-auto">
                            <code>{version.logic_text}</code>
                          </pre>
                        </details>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="usage">
          <Card>
            <CardHeader>
              <CardTitle>Usage Statistics</CardTitle>
              <CardDescription>
                Query activity over the past 30 days
              </CardDescription>
            </CardHeader>
            <CardContent>
              {usage.length === 0 ? (
                <p className="text-center text-muted-foreground py-8">No usage data available</p>
              ) : (
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={usageChartData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="date" tick={{ fontSize: 12 }} />
                    <YAxis />
                    <Tooltip />
                    <Line 
                      type="monotone" 
                      dataKey="queries" 
                      stroke="hsl(var(--primary))" 
                      strokeWidth={2}
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="impact">
          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Dashboards</CardTitle>
                <CardDescription>
                  Dashboards using this metric
                </CardDescription>
              </CardHeader>
              <CardContent>
                {impact?.dashboards.length === 0 ? (
                  <p className="text-center text-muted-foreground py-4">No dashboards found</p>
                ) : (
                  <div className="space-y-2">
                    {impact?.dashboards.map((d) => (
                      <div 
                        key={d.id}
                        className="flex items-center justify-between p-3 bg-muted/50 rounded-lg"
                      >
                        <span className="font-medium">{d.name}</span>
                        {d.url && (
                          <Link 
                            to={d.url} 
                            className="text-sm text-primary hover:underline"
                          >
                            View
                          </Link>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Pipelines</CardTitle>
                <CardDescription>
                  Data pipelines consuming this metric
                </CardDescription>
              </CardHeader>
              <CardContent>
                {impact?.pipelines.length === 0 ? (
                  <p className="text-center text-muted-foreground py-4">No pipelines found</p>
                ) : (
                  <div className="space-y-2">
                    {impact?.pipelines.map((p) => (
                      <div 
                        key={p.id}
                        className="flex items-center justify-between p-3 bg-muted/50 rounded-lg"
                      >
                        <span className="font-medium">{p.name}</span>
                        {p.schedule && (
                          <span className="text-sm text-muted-foreground">{p.schedule}</span>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="md:col-span-2">
              <CardHeader>
                <CardTitle>Query Statistics</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-center py-4">
                  <p className="text-4xl font-bold">{impact?.queries_count || 0}</p>
                  <p className="text-muted-foreground">Total queries in the last 30 days</p>
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>

      {/* New Version Dialog */}
      <Dialog open={showVersionDialog} onOpenChange={setShowVersionDialog}>
        <DialogContent className="sm:max-w-[600px]">
          <DialogHeader>
            <DialogTitle>Create New Version</DialogTitle>
            <DialogDescription>
              Create version {metric.version + 1} of {metric.name}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-4">
            <div className="space-y-2">
              <Label>Change Summary</Label>
              <Input
                value={versionForm.change_summary}
                onChange={(e) => setVersionForm({ ...versionForm, change_summary: e.target.value })}
                placeholder="What changed in this version?"
              />
            </div>
            <div className="space-y-2">
              <Label>Logic</Label>
              <Textarea
                value={versionForm.logic_text}
                onChange={(e) => setVersionForm({ ...versionForm, logic_text: e.target.value })}
                rows={10}
                className="font-mono text-sm"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setShowVersionDialog(false)}>
              Cancel
            </Button>
            <Button 
              onClick={handleCreateVersion} 
              disabled={isSaving || !versionForm.change_summary}
            >
              {isSaving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              Create Version
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Request Approval Dialog */}
      <Dialog open={showApprovalDialog} onOpenChange={setShowApprovalDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Request Certification</DialogTitle>
            <DialogDescription>
              Submit {metric.name} for review and certification
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-4">
            <div className="space-y-2">
              <Label>Comments (optional)</Label>
              <Textarea
                value={approvalComment}
                onChange={(e) => setApprovalComment(e.target.value)}
                placeholder="Add any notes for the reviewer..."
                rows={4}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setShowApprovalDialog(false)}>
              Cancel
            </Button>
            <Button onClick={handleRequestApproval} disabled={isSaving}>
              {isSaving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              Submit Request
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
