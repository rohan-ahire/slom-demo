import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { 
  CheckCircle2, 
  XCircle, 
  MessageSquare,
  Clock,
  Loader2,
  GitCompare,
  Send,
  Filter
} from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Separator } from '@/components/ui/separator';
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
} from '@/components/ui/dialog';
import { approvalsApi } from '@/lib/api';
import { formatDateTime, getStatusColor, cn } from '@/lib/utils';
import { useToast } from '@/components/ui/use-toast';
import { useAuth } from '@/lib/auth';
import type { ApprovalRequest } from '@/types';

export function ApprovalsPage() {
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('all');
  const [selectedApproval, setSelectedApproval] = useState<ApprovalRequest | null>(null);
  const [actionDialogOpen, setActionDialogOpen] = useState(false);
  const [actionType, setActionType] = useState<'approve' | 'changes' | 'reject'>('approve');
  const [comment, setComment] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    loadApprovals();
  }, [statusFilter]);

  const loadApprovals = async () => {
    setIsLoading(true);
    try {
      const data = await approvalsApi.list(
        statusFilter !== 'all' ? statusFilter : undefined
      );
      setApprovals(data);
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to load approvals',
        description: 'Could not fetch approval requests.',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const openActionDialog = (approval: ApprovalRequest, action: 'approve' | 'changes' | 'reject') => {
    setSelectedApproval(approval);
    setActionType(action);
    setComment('');
    setActionDialogOpen(true);
  };

  const handleAction = async () => {
    if (!selectedApproval) return;
    
    setIsSubmitting(true);
    try {
      switch (actionType) {
        case 'approve':
          await approvalsApi.approve(selectedApproval.id, comment || undefined);
          toast({
            title: 'Approved',
            description: `${selectedApproval.metric_name} has been certified.`,
          });
          break;
        case 'changes':
          await approvalsApi.requestChanges(selectedApproval.id, comment);
          toast({
            title: 'Changes requested',
            description: 'The submitter has been notified.',
          });
          break;
        case 'reject':
          await approvalsApi.reject(selectedApproval.id, comment || undefined);
          toast({
            title: 'Rejected',
            description: 'The request has been rejected.',
          });
          break;
      }
      setActionDialogOpen(false);
      loadApprovals();
    } catch {
      toast({
        variant: 'destructive',
        title: 'Action failed',
        description: 'Could not process your request.',
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const getActionDialogTitle = () => {
    switch (actionType) {
      case 'approve': return 'Approve Request';
      case 'changes': return 'Request Changes';
      case 'reject': return 'Reject Request';
    }
  };

  const getActionDialogDescription = () => {
    if (!selectedApproval) return '';
    switch (actionType) {
      case 'approve': 
        return `Approve ${selectedApproval.metric_name} v${selectedApproval.to_version} for certification`;
      case 'changes': 
        return `Request changes to ${selectedApproval.metric_name} before approval`;
      case 'reject': 
        return `Reject the certification request for ${selectedApproval.metric_name}`;
    }
  };

  const renderDiff = (oldLogic: string | null | undefined, newLogic: string | null | undefined) => {
    const oldLines = (oldLogic || '').split('\n');
    const newLines = (newLogic || '').split('\n');
    
    return (
      <div className="grid grid-cols-2 gap-4">
        <div>
          <h4 className="text-sm font-medium mb-2 text-muted-foreground">Previous Version</h4>
          <pre className="bg-muted/50 p-4 rounded-lg text-sm overflow-x-auto max-h-[300px] overflow-y-auto">
            {oldLines.map((line, i) => (
              <div key={i} className="diff-removed pl-2">{line || ' '}</div>
            ))}
          </pre>
        </div>
        <div>
          <h4 className="text-sm font-medium mb-2 text-muted-foreground">New Version</h4>
          <pre className="bg-muted/50 p-4 rounded-lg text-sm overflow-x-auto max-h-[300px] overflow-y-auto">
            {newLines.map((line, i) => (
              <div key={i} className="diff-added pl-2">{line || ' '}</div>
            ))}
          </pre>
        </div>
      </div>
    );
  };

  if (isLoading) {
    return (
      <div className="flex h-[50vh] items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Approval Inbox</h1>
          <p className="text-muted-foreground">
            Review and manage certification requests
          </p>
        </div>
        
        <Select value={statusFilter} onValueChange={setStatusFilter}>
          <SelectTrigger className="w-[180px]">
            <Filter className="h-4 w-4 mr-2" />
            <SelectValue placeholder="Filter by status" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Requests</SelectItem>
            <SelectItem value="pending">Pending</SelectItem>
            <SelectItem value="approved">Approved</SelectItem>
            <SelectItem value="changes_requested">Changes Requested</SelectItem>
            <SelectItem value="rejected">Rejected</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* Stats */}
      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-2">
              <Clock className="h-5 w-5 text-blue-500" />
              <span className="text-2xl font-bold">
                {approvals.filter(a => a.status === 'pending').length}
              </span>
            </div>
            <p className="text-sm text-muted-foreground mt-1">Pending</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 text-emerald-500" />
              <span className="text-2xl font-bold">
                {approvals.filter(a => a.status === 'approved').length}
              </span>
            </div>
            <p className="text-sm text-muted-foreground mt-1">Approved</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-2">
              <MessageSquare className="h-5 w-5 text-orange-500" />
              <span className="text-2xl font-bold">
                {approvals.filter(a => a.status === 'changes_requested').length}
              </span>
            </div>
            <p className="text-sm text-muted-foreground mt-1">Changes Requested</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-2">
              <XCircle className="h-5 w-5 text-red-500" />
              <span className="text-2xl font-bold">
                {approvals.filter(a => a.status === 'rejected').length}
              </span>
            </div>
            <p className="text-sm text-muted-foreground mt-1">Rejected</p>
          </CardContent>
        </Card>
      </div>

      {/* Approvals List */}
      {approvals.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16">
            <Clock className="h-12 w-12 text-muted-foreground mb-4" />
            <h3 className="text-lg font-medium mb-1">No approval requests</h3>
            <p className="text-muted-foreground text-center">
              {statusFilter !== 'all' 
                ? `No ${statusFilter.replace('_', ' ')} requests found`
                : 'All caught up! No pending requests.'
              }
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {approvals.map((approval) => (
            <Card key={approval.id} className="overflow-hidden">
              <CardHeader className="bg-muted/30">
                <div className="flex items-start justify-between">
                  <div>
                    <CardTitle className="flex items-center gap-3">
                      <Link 
                        to={`/metrics/${approval.metric_id}`}
                        className="hover:text-primary hover:underline"
                      >
                        {approval.metric_name}
                      </Link>
                      <Badge className={getStatusColor(approval.status)}>
                        {approval.status.replace('_', ' ')}
                      </Badge>
                    </CardTitle>
                    <CardDescription className="mt-1">
                      Version {approval.from_version} → {approval.to_version}
                      <span className="mx-2">•</span>
                      Requested by {approval.requested_by_name}
                      <span className="mx-2">•</span>
                      {formatDateTime(approval.requested_at)}
                    </CardDescription>
                  </div>
                  
                  {hasPermission('approve_requests') && approval.status === 'pending' && (
                    <div className="flex gap-2">
                      <Button 
                        size="sm" 
                        variant="outline"
                        onClick={() => openActionDialog(approval, 'changes')}
                      >
                        <MessageSquare className="h-4 w-4 mr-1" />
                        Request Changes
                      </Button>
                      <Button 
                        size="sm" 
                        variant="outline"
                        className="text-red-600 hover:text-red-700"
                        onClick={() => openActionDialog(approval, 'reject')}
                      >
                        <XCircle className="h-4 w-4 mr-1" />
                        Reject
                      </Button>
                      <Button 
                        size="sm"
                        onClick={() => openActionDialog(approval, 'approve')}
                      >
                        <CheckCircle2 className="h-4 w-4 mr-1" />
                        Approve
                      </Button>
                    </div>
                  )}
                </div>
              </CardHeader>
              
              <CardContent className="pt-6">
                {/* Diff View */}
                <div className="mb-6">
                  <div className="flex items-center gap-2 mb-4">
                    <GitCompare className="h-5 w-5 text-muted-foreground" />
                    <h4 className="font-medium">Logic Changes</h4>
                  </div>
                  {renderDiff(approval.old_logic, approval.new_logic)}
                </div>

                {/* Comments */}
                {approval.comments.length > 0 && (
                  <>
                    <Separator className="my-4" />
                    <div>
                      <h4 className="font-medium mb-4">Comments</h4>
                      <div className="space-y-3">
                        {approval.comments.map((comment) => (
                          <div 
                            key={comment.id}
                            className="bg-muted/50 rounded-lg p-4"
                          >
                            <div className="flex items-center justify-between mb-2">
                              <span className="font-medium text-sm">
                                {comment.author_name}
                              </span>
                              <span className="text-xs text-muted-foreground">
                                {formatDateTime(comment.created_at)}
                              </span>
                            </div>
                            <p className="text-sm">{comment.content}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  </>
                )}

                {/* Review info */}
                {approval.reviewed_by && (
                  <>
                    <Separator className="my-4" />
                    <div className="flex items-center gap-2 text-sm text-muted-foreground">
                      <span>
                        Reviewed by {approval.reviewed_by_name} on {formatDateTime(approval.reviewed_at!)}
                      </span>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Action Dialog */}
      <Dialog open={actionDialogOpen} onOpenChange={setActionDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{getActionDialogTitle()}</DialogTitle>
            <DialogDescription>{getActionDialogDescription()}</DialogDescription>
          </DialogHeader>
          <div className="py-4">
            <Textarea
              placeholder={actionType === 'changes' ? 'Describe the changes needed...' : 'Add a comment (optional)...'}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              rows={4}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setActionDialogOpen(false)}>
              Cancel
            </Button>
            <Button 
              onClick={handleAction} 
              disabled={isSubmitting || (actionType === 'changes' && !comment)}
              variant={actionType === 'reject' ? 'destructive' : 'default'}
            >
              {isSubmitting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              {actionType === 'approve' && <CheckCircle2 className="h-4 w-4 mr-2" />}
              {actionType === 'changes' && <Send className="h-4 w-4 mr-2" />}
              {actionType === 'reject' && <XCircle className="h-4 w-4 mr-2" />}
              {actionType === 'approve' ? 'Approve' : actionType === 'changes' ? 'Send Feedback' : 'Reject'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
