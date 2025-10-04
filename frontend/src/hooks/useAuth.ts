import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { authAPI } from '@/lib/api';
import { useAuthStore } from '@/store/authStore';

export function useAuth() {
  const { user, token, isAuthenticated, login, logout: logoutStore } = useAuthStore();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  // Get current user
  const { data: currentUser, isLoading } = useQuery({
    queryKey: ['currentUser'],
    queryFn: authAPI.getCurrentUser,
    enabled: isAuthenticated && !!token,
    retry: false,
  });

  // Login mutation
  const loginMutation = useMutation({
    mutationFn: ({ username, password }: { username: string; password: string }) =>
      authAPI.login(username, password),
    onSuccess: async (data: { access_token: string; token_type: string }) => {
      // Store token first
      localStorage.setItem('token', data.access_token);
      
      // Then fetch user data (now the token will be in the header)
      try {
        const user = await authAPI.getCurrentUser();
        login(data.access_token, user);
        queryClient.invalidateQueries({ queryKey: ['currentUser'] });
        navigate('/');
      } catch (error) {
        console.error('Failed to get user info:', error);
        // Even if user fetch fails, we have the token, so try to navigate
        navigate('/');
      }
    },
  });

  // Register mutation
  const registerMutation = useMutation({
    mutationFn: async ({ username, password }: { username: string; password: string }) => {
      // First register the user
      const user = await authAPI.register(username, password);
      // Then login to get the token
      const authData = await authAPI.login(username, password);
      return { token: authData.access_token, user };
    },
    onSuccess: async (data: { token: string; user: any }) => {
      // Store token first
      localStorage.setItem('token', data.token);
      login(data.token, data.user);
      navigate('/');
    },
  });

  // Logout mutation
  const logoutMutation = useMutation({
    mutationFn: authAPI.logout,
    onSuccess: () => {
      logoutStore();
      queryClient.clear();
      navigate('/login');
    },
    onError: () => {
      // Even if the API call fails (e.g., token already invalid), 
      // still clear local state and redirect
      logoutStore();
      queryClient.clear();
      navigate('/login');
    },
  });

  return {
    user: currentUser || user,
    isAuthenticated,
    isLoading,
    login: loginMutation.mutate,
    register: registerMutation.mutate,
    logout: logoutMutation.mutate,
    loginError: loginMutation.error,
    registerError: registerMutation.error,
    isLoggingIn: loginMutation.isPending,
    isRegistering: registerMutation.isPending,
  };
}
