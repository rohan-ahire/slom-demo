import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Database, Loader2 } from 'lucide-react';
import { useAuth } from '@/lib/auth';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { useToast } from '@/components/ui/use-toast';
import type { UserRole } from '@/types';

export function LoginPage() {
  const navigate = useNavigate();
  const { login, demoLogin } = useAuth();
  const { toast } = useToast();
  
  const [isLoading, setIsLoading] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [demoEmail, setDemoEmail] = useState('demo@example.com');
  const [demoRole, setDemoRole] = useState<UserRole>('analyst');

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    
    try {
      await login(email, password);
      navigate('/');
    } catch {
      toast({
        variant: 'destructive',
        title: 'Login failed',
        description: 'Invalid email or password. Try demo login instead.',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleDemoLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    
    try {
      await demoLogin(demoEmail, demoRole);
      toast({
        title: 'Welcome to SLOM Registry',
        description: `Logged in as ${demoRole}`,
      });
      navigate('/');
    } catch {
      toast({
        variant: 'destructive',
        title: 'Demo login failed',
        description: 'Could not start demo session.',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const quickLogin = async (role: UserRole) => {
    const emails: Record<UserRole, string> = {
      admin: 'admin@example.com',
      steward: 'sarah.steward@example.com',
      analyst: 'ana.analyst@example.com',
      viewer: 'viewer@example.com',
    };
    const passwords: Record<UserRole, string> = {
      admin: 'admin123',
      steward: 'steward123',
      analyst: 'analyst123',
      viewer: 'viewer123',
    };
    
    setIsLoading(true);
    try {
      await login(emails[role], passwords[role]);
      navigate('/');
    } catch {
      // Fall back to demo login
      await demoLogin(emails[role], role);
      navigate('/');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-100 dark:from-slate-950 dark:via-slate-900 dark:to-indigo-950 p-4">
      {/* Background pattern */}
      <div className="absolute inset-0 bg-[url('data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNjAiIGhlaWdodD0iNjAiIHZpZXdCb3g9IjAgMCA2MCA2MCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48ZyBmaWxsPSJub25lIiBmaWxsLXJ1bGU9ImV2ZW5vZGQiPjxnIGZpbGw9IiMyMjIiIGZpbGwtb3BhY2l0eT0iMC4wMyI+PGNpcmNsZSBjeD0iMzAiIGN5PSIzMCIgcj0iMiIvPjwvZz48L2c+PC9zdmc+')] opacity-50" />
      
      <div className="relative w-full max-w-md animate-fade-in">
        {/* Logo */}
        <div className="flex flex-col items-center mb-8">
          <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-primary shadow-lg shadow-primary/25 mb-4">
            <Database className="h-8 w-8 text-primary-foreground" />
          </div>
          <h1 className="text-3xl font-bold tracking-tight">SLOM Registry</h1>
          <p className="text-muted-foreground mt-1">Semantic Layer Operating Model</p>
        </div>

        <Card className="shadow-xl border-0">
          <CardHeader className="text-center pb-2">
            <CardTitle className="text-xl">Sign in to your account</CardTitle>
            <CardDescription>
              Choose a login method below
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Tabs defaultValue="demo" className="w-full">
              <TabsList className="grid w-full grid-cols-2 mb-4">
                <TabsTrigger value="demo">Demo Login</TabsTrigger>
                <TabsTrigger value="credentials">Credentials</TabsTrigger>
              </TabsList>
              
              <TabsContent value="demo" className="space-y-4">
                {/* Quick access buttons */}
                <div className="grid grid-cols-2 gap-2">
                  <Button
                    variant="outline"
                    className="h-auto py-3 flex flex-col items-center gap-1"
                    onClick={() => quickLogin('admin')}
                    disabled={isLoading}
                  >
                    <span className="font-medium">Admin</span>
                    <span className="text-xs text-muted-foreground">Full access</span>
                  </Button>
                  <Button
                    variant="outline"
                    className="h-auto py-3 flex flex-col items-center gap-1"
                    onClick={() => quickLogin('steward')}
                    disabled={isLoading}
                  >
                    <span className="font-medium">Steward</span>
                    <span className="text-xs text-muted-foreground">Approve & certify</span>
                  </Button>
                  <Button
                    variant="outline"
                    className="h-auto py-3 flex flex-col items-center gap-1"
                    onClick={() => quickLogin('analyst')}
                    disabled={isLoading}
                  >
                    <span className="font-medium">Analyst</span>
                    <span className="text-xs text-muted-foreground">Create & propose</span>
                  </Button>
                  <Button
                    variant="outline"
                    className="h-auto py-3 flex flex-col items-center gap-1"
                    onClick={() => quickLogin('viewer')}
                    disabled={isLoading}
                  >
                    <span className="font-medium">Viewer</span>
                    <span className="text-xs text-muted-foreground">Read only</span>
                  </Button>
                </div>

                <div className="relative">
                  <div className="absolute inset-0 flex items-center">
                    <span className="w-full border-t" />
                  </div>
                  <div className="relative flex justify-center text-xs uppercase">
                    <span className="bg-card px-2 text-muted-foreground">Or customize</span>
                  </div>
                </div>

                <form onSubmit={handleDemoLogin} className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="demo-email">Email</Label>
                    <Input
                      id="demo-email"
                      type="email"
                      value={demoEmail}
                      onChange={(e) => setDemoEmail(e.target.value)}
                      placeholder="demo@example.com"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="demo-role">Role</Label>
                    <Select value={demoRole} onValueChange={(v) => setDemoRole(v as UserRole)}>
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="viewer">Viewer - Read only</SelectItem>
                        <SelectItem value="analyst">Analyst - Create & propose</SelectItem>
                        <SelectItem value="steward">Steward - Approve & certify</SelectItem>
                        <SelectItem value="admin">Admin - Full access</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <Button type="submit" className="w-full" disabled={isLoading}>
                    {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                    Start Demo Session
                  </Button>
                </form>
              </TabsContent>

              <TabsContent value="credentials" className="space-y-4">
                <form onSubmit={handleLogin} className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="email">Email</Label>
                    <Input
                      id="email"
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@example.com"
                      required
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="password">Password</Label>
                    <Input
                      id="password"
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      required
                    />
                  </div>
                  <Button type="submit" className="w-full" disabled={isLoading}>
                    {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                    Sign In
                  </Button>
                </form>

                <div className="text-center text-sm text-muted-foreground">
                  <p>Demo credentials:</p>
                  <p className="font-mono text-xs mt-1">
                    admin@example.com / admin123
                  </p>
                </div>
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>

        <p className="text-center text-sm text-muted-foreground mt-6">
          Powered by Databricks Lakebase
        </p>
      </div>
    </div>
  );
}
