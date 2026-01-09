import { useState, useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { 
  Search, 
  Plus, 
  Filter, 
  ArrowUpDown,
  Loader2,
  Database
} from 'lucide-react';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { 
  Select, 
  SelectContent, 
  SelectItem, 
  SelectTrigger, 
  SelectValue 
} from '@/components/ui/select';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { metricsApi, adminApi } from '@/lib/api';
import { formatRelativeTime, getStatusColor, cn } from '@/lib/utils';
import { useToast } from '@/components/ui/use-toast';
import { useAuth } from '@/lib/auth';
import type { Metric, Domain } from '@/types';

export function MetricsPage() {
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  
  const [metrics, setMetrics] = useState<Metric[]>([]);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  
  // Filters
  const [search, setSearch] = useState(searchParams.get('q') || '');
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') || 'all');
  const [domainFilter, setDomainFilter] = useState(searchParams.get('domain') || 'all');
  const [sortBy, setSortBy] = useState(searchParams.get('sort') || 'updated_at');
  const [sortOrder, setSortOrder] = useState(searchParams.get('order') || 'desc');

  // New metric form
  const [newMetric, setNewMetric] = useState({
    name: '',
    domain: '',
    description: '',
    definition_text: '',
    logic_text: '',
  });

  useEffect(() => {
    loadData();
  }, [statusFilter, domainFilter, sortBy, sortOrder]);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [metricsData, domainsData] = await Promise.all([
        metricsApi.list({
          status: statusFilter !== 'all' ? statusFilter : undefined,
          domain: domainFilter !== 'all' ? domainFilter : undefined,
          q: search || undefined,
          sort: sortBy,
          order: sortOrder,
        }),
        adminApi.listDomains(),
      ]);
      setMetrics(metricsData);
      setDomains(domainsData);
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to load metrics',
        description: 'Could not fetch metrics data.',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setSearchParams({ q: search, status: statusFilter, domain: domainFilter });
    loadData();
  };

  const handleCreateMetric = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsCreating(true);
    
    try {
      await metricsApi.create(newMetric);
      toast({
        title: 'Metric created',
        description: `${newMetric.name} has been created as a draft.`,
      });
      setCreateDialogOpen(false);
      setNewMetric({
        name: '',
        domain: '',
        description: '',
        definition_text: '',
        logic_text: '',
      });
      loadData();
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to create metric',
        description: 'Could not create the new metric.',
      });
    } finally {
      setIsCreating(false);
    }
  };

  const toggleSort = (field: string) => {
    if (sortBy === field) {
      setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setSortBy(field);
      setSortOrder('desc');
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Metrics Catalog</h1>
          <p className="text-muted-foreground">
            Browse, search, and manage your semantic layer metrics
          </p>
        </div>
        {hasPermission('create_metrics') && (
          <Dialog open={createDialogOpen} onOpenChange={setCreateDialogOpen}>
            <DialogTrigger asChild>
              <Button className="gap-2">
                <Plus className="h-4 w-4" />
                New Metric
              </Button>
            </DialogTrigger>
            <DialogContent className="sm:max-w-[600px]">
              <form onSubmit={handleCreateMetric}>
                <DialogHeader>
                  <DialogTitle>Create New Metric</DialogTitle>
                  <DialogDescription>
                    Define a new metric for your semantic layer. It will be created as a draft.
                  </DialogDescription>
                </DialogHeader>
                <div className="grid gap-4 py-4">
                  <div className="grid grid-cols-2 gap-4">
                    <div className="space-y-2">
                      <Label htmlFor="name">Name</Label>
                      <Input
                        id="name"
                        value={newMetric.name}
                        onChange={(e) => setNewMetric({ ...newMetric, name: e.target.value })}
                        placeholder="e.g., Revenue"
                        required
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="domain">Domain</Label>
                      <Select 
                        value={newMetric.domain} 
                        onValueChange={(v) => setNewMetric({ ...newMetric, domain: v })}
                      >
                        <SelectTrigger>
                          <SelectValue placeholder="Select domain" />
                        </SelectTrigger>
                        <SelectContent>
                          {domains.map((d) => (
                            <SelectItem key={d.id} value={d.name}>
                              {d.name}
                            </SelectItem>
                          ))}
                          <SelectItem value="Other">Other</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="description">Description</Label>
                    <Textarea
                      id="description"
                      value={newMetric.description}
                      onChange={(e) => setNewMetric({ ...newMetric, description: e.target.value })}
                      placeholder="What does this metric measure?"
                      rows={2}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="definition">Business Definition</Label>
                    <Textarea
                      id="definition"
                      value={newMetric.definition_text}
                      onChange={(e) => setNewMetric({ ...newMetric, definition_text: e.target.value })}
                      placeholder="Business intent and how this metric should be interpreted"
                      rows={2}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="logic">Logic (SQL/YAML)</Label>
                    <Textarea
                      id="logic"
                      value={newMetric.logic_text}
                      onChange={(e) => setNewMetric({ ...newMetric, logic_text: e.target.value })}
                      placeholder="SELECT SUM(amount) FROM orders..."
                      rows={4}
                      className="font-mono text-sm"
                    />
                  </div>
                </div>
                <DialogFooter>
                  <Button type="button" variant="outline" onClick={() => setCreateDialogOpen(false)}>
                    Cancel
                  </Button>
                  <Button type="submit" disabled={isCreating || !newMetric.name || !newMetric.domain}>
                    {isCreating && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                    Create Metric
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        )}
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="pt-6">
          <div className="flex flex-col sm:flex-row gap-4">
            <form onSubmit={handleSearch} className="flex-1">
              <div className="relative">
                <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  placeholder="Search metrics..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="pl-10"
                />
              </div>
            </form>
            
            <div className="flex gap-2">
              <Select value={statusFilter} onValueChange={setStatusFilter}>
                <SelectTrigger className="w-[140px]">
                  <Filter className="h-4 w-4 mr-2" />
                  <SelectValue placeholder="Status" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Status</SelectItem>
                  <SelectItem value="draft">Draft</SelectItem>
                  <SelectItem value="certified">Certified</SelectItem>
                  <SelectItem value="deprecated">Deprecated</SelectItem>
                </SelectContent>
              </Select>

              <Select value={domainFilter} onValueChange={setDomainFilter}>
                <SelectTrigger className="w-[160px]">
                  <SelectValue placeholder="Domain" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Domains</SelectItem>
                  {domains.map((d) => (
                    <SelectItem key={d.id} value={d.name}>
                      {d.name} ({d.metric_count})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <Button 
                variant="outline" 
                size="icon"
                onClick={() => toggleSort('updated_at')}
              >
                <ArrowUpDown className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Metrics Grid */}
      {isLoading ? (
        <div className="flex h-[40vh] items-center justify-center">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      ) : metrics.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16">
            <Database className="h-12 w-12 text-muted-foreground mb-4" />
            <h3 className="text-lg font-medium mb-1">No metrics found</h3>
            <p className="text-muted-foreground text-center mb-4">
              {search || statusFilter !== 'all' || domainFilter !== 'all'
                ? 'Try adjusting your filters'
                : 'Get started by creating your first metric'}
            </p>
            {hasPermission('create_metrics') && (
              <Button onClick={() => setCreateDialogOpen(true)}>
                <Plus className="h-4 w-4 mr-2" />
                Create Metric
              </Button>
            )}
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {metrics.map((metric, index) => (
            <Link 
              key={metric.id} 
              to={`/metrics/${metric.id}`}
              className="group"
              style={{ animationDelay: `${index * 50}ms` }}
            >
              <Card className={cn(
                "h-full transition-all hover:shadow-lg hover:border-primary/50",
                "opacity-0 animate-fade-in"
              )}>
                <CardContent className="p-5">
                  <div className="flex items-start justify-between mb-3">
                    <div className="flex-1 min-w-0">
                      <h3 className="font-semibold text-lg group-hover:text-primary transition-colors truncate">
                        {metric.name}
                      </h3>
                      <p className="text-sm text-muted-foreground">{metric.domain}</p>
                    </div>
                    <Badge className={cn("ml-2 flex-shrink-0", getStatusColor(metric.status))}>
                      {metric.status}
                    </Badge>
                  </div>
                  
                  <p className="text-sm text-muted-foreground line-clamp-2 mb-4 min-h-[40px]">
                    {metric.description || metric.definition_text || 'No description'}
                  </p>
                  
                  <div className="flex items-center justify-between text-xs text-muted-foreground pt-3 border-t">
                    <div className="flex items-center gap-2">
                      <span>v{metric.version}</span>
                      <span>•</span>
                      <span>{metric.owner_name}</span>
                    </div>
                    <span>{formatRelativeTime(metric.updated_at)}</span>
                  </div>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      )}

      {/* Results count */}
      {!isLoading && metrics.length > 0 && (
        <p className="text-sm text-muted-foreground text-center">
          Showing {metrics.length} metric{metrics.length !== 1 ? 's' : ''}
        </p>
      )}
    </div>
  );
}
