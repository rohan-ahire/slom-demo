import { useState, useEffect } from 'react';
import { Navigate } from 'react-router-dom';
import { 
  Users, 
  Plus, 
  Edit2, 
  Trash2,
  Loader2,
  Shield,
  Database,
  Activity
} from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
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
import { adminApi } from '@/lib/api';
import { getRoleColor, formatDateTime } from '@/lib/utils';
import { useToast } from '@/components/ui/use-toast';
import { useAuth } from '@/lib/auth';
import type { User, Domain, AdminStats, UserRole } from '@/types';

// Simple table component since we didn't add it earlier
function SimpleTable({ children, className }: { children: React.ReactNode; className?: string }) {
  return <table className={`w-full ${className}`}>{children}</table>;
}

export function AdminPage() {
  const { hasRole, user: currentUser } = useAuth();
  const { toast } = useToast();
  
  const [users, setUsers] = useState<User[]>([]);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  
  const [userDialogOpen, setUserDialogOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  
  const [userForm, setUserForm] = useState({
    email: '',
    name: '',
    password: '',
    role: 'viewer' as UserRole,
    domain: '',
  });

  // Redirect if not admin
  if (!hasRole('admin')) {
    return <Navigate to="/" replace />;
  }

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [usersData, domainsData, statsData] = await Promise.all([
        adminApi.listUsers(),
        adminApi.listDomains(),
        adminApi.getStats(),
      ]);
      setUsers(usersData);
      setDomains(domainsData);
      setStats(statsData);
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to load data',
        description: 'Could not fetch admin data.',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const openCreateDialog = () => {
    setEditingUser(null);
    setUserForm({
      email: '',
      name: '',
      password: '',
      role: 'viewer',
      domain: '',
    });
    setUserDialogOpen(true);
  };

  const openEditDialog = (user: User) => {
    setEditingUser(user);
    setUserForm({
      email: user.email,
      name: user.name,
      password: '',
      role: user.role,
      domain: user.domain || '',
    });
    setUserDialogOpen(true);
  };

  const handleSaveUser = async () => {
    setIsSubmitting(true);
    try {
      if (editingUser) {
        await adminApi.updateUser(editingUser.id, {
          name: userForm.name,
          role: userForm.role,
          domain: userForm.domain || undefined,
          password: userForm.password || undefined,
        });
        toast({
          title: 'User updated',
          description: `${userForm.name} has been updated.`,
        });
      } else {
        await adminApi.createUser({
          email: userForm.email,
          name: userForm.name,
          password: userForm.password,
          role: userForm.role,
          domain: userForm.domain || undefined,
        });
        toast({
          title: 'User created',
          description: `${userForm.name} has been added.`,
        });
      }
      setUserDialogOpen(false);
      loadData();
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to save user',
        description: 'Could not save user changes.',
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDeleteUser = async (user: User) => {
    if (user.id === currentUser?.id) {
      toast({
        variant: 'destructive',
        title: 'Cannot delete',
        description: 'You cannot delete your own account.',
      });
      return;
    }

    if (!confirm(`Are you sure you want to deactivate ${user.name}?`)) {
      return;
    }

    try {
      await adminApi.deleteUser(user.id);
      toast({
        title: 'User deactivated',
        description: `${user.name} has been deactivated.`,
      });
      loadData();
    } catch {
      toast({
        variant: 'destructive',
        title: 'Failed to delete',
        description: 'Could not deactivate user.',
      });
    }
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
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Administration</h1>
        <p className="text-muted-foreground">
          Manage users, roles, and system settings
        </p>
      </div>

      {/* Stats */}
      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-3">
              <Users className="h-5 w-5 text-muted-foreground" />
              <div>
                <p className="text-2xl font-bold">{stats?.total_users || 0}</p>
                <p className="text-sm text-muted-foreground">Total Users</p>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-3">
              <Database className="h-5 w-5 text-muted-foreground" />
              <div>
                <p className="text-2xl font-bold">{stats?.total_metrics || 0}</p>
                <p className="text-sm text-muted-foreground">Total Metrics</p>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-3">
              <Activity className="h-5 w-5 text-muted-foreground" />
              <div>
                <p className="text-2xl font-bold">{stats?.pending_approvals || 0}</p>
                <p className="text-sm text-muted-foreground">Pending Approvals</p>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-3">
              <Shield className="h-5 w-5 text-muted-foreground" />
              <div>
                <p className="text-2xl font-bold">
                  {stats?.metric_status_counts?.certified || 0}
                </p>
                <p className="text-sm text-muted-foreground">Certified Metrics</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Tabs */}
      <Tabs defaultValue="users" className="space-y-4">
        <TabsList>
          <TabsTrigger value="users">
            <Users className="h-4 w-4 mr-2" />
            Users
          </TabsTrigger>
          <TabsTrigger value="domains">
            <Database className="h-4 w-4 mr-2" />
            Domains
          </TabsTrigger>
          <TabsTrigger value="roles">
            <Shield className="h-4 w-4 mr-2" />
            Role Distribution
          </TabsTrigger>
        </TabsList>

        <TabsContent value="users">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>User Management</CardTitle>
                <CardDescription>
                  Create, edit, and manage user accounts and roles
                </CardDescription>
              </div>
              <Button onClick={openCreateDialog}>
                <Plus className="h-4 w-4 mr-2" />
                Add User
              </Button>
            </CardHeader>
            <CardContent>
              <div className="rounded-xl border overflow-hidden">
                <SimpleTable>
                  <thead className="bg-muted/50">
                    <tr>
                      <th className="text-left p-4 font-medium">Name</th>
                      <th className="text-left p-4 font-medium">Email</th>
                      <th className="text-left p-4 font-medium">Role</th>
                      <th className="text-left p-4 font-medium">Domain</th>
                      <th className="text-left p-4 font-medium">Status</th>
                      <th className="text-right p-4 font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((user) => (
                      <tr key={user.id} className="border-t">
                        <td className="p-4 font-medium">{user.name}</td>
                        <td className="p-4 text-muted-foreground">{user.email}</td>
                        <td className="p-4">
                          <Badge className={getRoleColor(user.role)}>
                            {user.role}
                          </Badge>
                        </td>
                        <td className="p-4 text-muted-foreground">
                          {user.domain || '-'}
                        </td>
                        <td className="p-4">
                          <Badge variant={user.is_active ? 'outline' : 'secondary'}>
                            {user.is_active ? 'Active' : 'Inactive'}
                          </Badge>
                        </td>
                        <td className="p-4 text-right">
                          <div className="flex justify-end gap-2">
                            <Button 
                              variant="ghost" 
                              size="icon"
                              onClick={() => openEditDialog(user)}
                            >
                              <Edit2 className="h-4 w-4" />
                            </Button>
                            <Button 
                              variant="ghost" 
                              size="icon"
                              onClick={() => handleDeleteUser(user)}
                              disabled={user.id === currentUser?.id}
                            >
                              <Trash2 className="h-4 w-4" />
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </SimpleTable>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="domains">
          <Card>
            <CardHeader>
              <CardTitle>Business Domains</CardTitle>
              <CardDescription>
                Domains are automatically derived from metrics
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                {domains.map((domain) => (
                  <Card key={domain.id}>
                    <CardContent className="pt-6">
                      <div className="flex items-center justify-between mb-2">
                        <h3 className="font-semibold">{domain.name}</h3>
                        <Badge variant="outline">{domain.metric_count} metrics</Badge>
                      </div>
                      <p className="text-sm text-muted-foreground">
                        {domain.description}
                      </p>
                    </CardContent>
                  </Card>
                ))}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="roles">
          <Card>
            <CardHeader>
              <CardTitle>Role Distribution</CardTitle>
              <CardDescription>
                User distribution across roles
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid gap-4 md:grid-cols-4">
                {Object.entries(stats?.role_counts || {}).map(([role, count]) => (
                  <Card key={role}>
                    <CardContent className="pt-6">
                      <div className="flex items-center justify-between">
                        <div>
                          <Badge className={getRoleColor(role)}>{role}</Badge>
                          <p className="text-3xl font-bold mt-2">{count}</p>
                        </div>
                        <Shield className="h-8 w-8 text-muted-foreground/30" />
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </div>

              <div className="mt-8">
                <h4 className="font-medium mb-4">Role Permissions</h4>
                <div className="rounded-xl border overflow-hidden">
                  <SimpleTable>
                    <thead className="bg-muted/50">
                      <tr>
                        <th className="text-left p-4 font-medium">Permission</th>
                        <th className="text-center p-4 font-medium">Viewer</th>
                        <th className="text-center p-4 font-medium">Analyst</th>
                        <th className="text-center p-4 font-medium">Steward</th>
                        <th className="text-center p-4 font-medium">Admin</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[
                        ['Read Metrics', true, true, true, true],
                        ['Create Metrics', false, true, true, true],
                        ['Update Metrics', false, true, true, true],
                        ['Create Versions', false, true, true, true],
                        ['Request Approval', false, true, true, true],
                        ['Approve Requests', false, false, true, true],
                        ['Certify Metrics', false, false, true, true],
                        ['Deprecate Metrics', false, false, true, true],
                        ['Manage Users', false, false, false, true],
                        ['Admin Access', false, false, false, true],
                      ].map(([permission, ...roles]) => (
                        <tr key={permission as string} className="border-t">
                          <td className="p-4 font-medium">{permission}</td>
                          {roles.map((hasPermission, i) => (
                            <td key={i} className="p-4 text-center">
                              {hasPermission ? '✓' : '—'}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </SimpleTable>
                </div>
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {/* User Dialog */}
      <Dialog open={userDialogOpen} onOpenChange={setUserDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {editingUser ? 'Edit User' : 'Create User'}
            </DialogTitle>
            <DialogDescription>
              {editingUser 
                ? `Update ${editingUser.name}'s account details`
                : 'Add a new user to the system'
              }
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-4">
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label>Name</Label>
                <Input
                  value={userForm.name}
                  onChange={(e) => setUserForm({ ...userForm, name: e.target.value })}
                  placeholder="John Doe"
                />
              </div>
              <div className="space-y-2">
                <Label>Email</Label>
                <Input
                  type="email"
                  value={userForm.email}
                  onChange={(e) => setUserForm({ ...userForm, email: e.target.value })}
                  placeholder="john@example.com"
                  disabled={!!editingUser}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label>Role</Label>
                <Select 
                  value={userForm.role} 
                  onValueChange={(v) => setUserForm({ ...userForm, role: v as UserRole })}
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="viewer">Viewer</SelectItem>
                    <SelectItem value="analyst">Analyst</SelectItem>
                    <SelectItem value="steward">Steward</SelectItem>
                    <SelectItem value="admin">Admin</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label>Domain (optional)</Label>
                <Select 
                  value={userForm.domain} 
                  onValueChange={(v) => setUserForm({ ...userForm, domain: v })}
                >
                  <SelectTrigger>
                    <SelectValue placeholder="Select domain" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="">None</SelectItem>
                    {domains.map((d) => (
                      <SelectItem key={d.id} value={d.name}>
                        {d.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="space-y-2">
              <Label>
                {editingUser ? 'New Password (leave blank to keep)' : 'Password'}
              </Label>
              <Input
                type="password"
                value={userForm.password}
                onChange={(e) => setUserForm({ ...userForm, password: e.target.value })}
                placeholder="••••••••"
                required={!editingUser}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setUserDialogOpen(false)}>
              Cancel
            </Button>
            <Button 
              onClick={handleSaveUser} 
              disabled={isSubmitting || !userForm.name || (!editingUser && (!userForm.email || !userForm.password))}
            >
              {isSubmitting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              {editingUser ? 'Update' : 'Create'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
