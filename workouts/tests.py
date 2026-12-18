from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from .models import Exercise, WorkOutRoutine

User = get_user_model()

class ExerciseAPITests(APITestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(username='user1', password='password123')
        self.user2 = User.objects.create_user(username='user2', password='password123')
        self.admin = User.objects.create_user(
            username='admin', password='password123', is_staff=True
        )
        
        self.shared_ex = Exercise.objects.create(
            name='Deadlift', description='Legs', user=None, is_custom=False
        )
        self.user1_ex = Exercise.objects.create(
            name='User1 Custom', description='', user=self.user1, is_custom=True
        )
        self.user2_ex = Exercise.objects.create(
            name='User2 Custom', description='', user=self.user2, is_custom=True
        )
        
        self.list_url = reverse('exercise_list')
        
    def test_anonymous_user_denied(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        
    def test_queryset_isolation(self):
        self.client.force_authenticate(user=self.user1)
        response = self.client.get(self.list_url)
            
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned_ids = [item['id'] for item in response.data]
        self.assertIn(self.user1_ex.id, returned_ids)
        self.assertIn(self.shared_ex.id, returned_ids)
        self.assertNotIn(self.user2_ex.id, returned_ids)
        
    def test_regular_user_cannot_delete_shared_exercise(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse('exercise_detail', args=[self.shared_ex.id])
        response = self.client.delete(url)
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Exercise.objects.filter(id=self.shared_ex.id).exists())
        
    def test_admin_can_delete_shared_exercise(self):
        self.client.force_authenticate(user=self.admin)
        url = reverse('exercise_detail', args=[self.shared_ex.id])
        response = self.client.delete(url)
        
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Exercise.objects.filter(id=self.shared_ex.id).exists())
        
        
    def test_user_can_create_custom_exercise(self):
        self.client.force_authenticate(user=self.user1)
        payload = {'name': 'Weighted Dip', 'description': 'Chest'}
        response = self.client.post(self.list_url, payload)
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created_ex = Exercise.objects.get(name='Weighted Dip')
        self.assertEqual(created_ex.user, self.user1)
        self.assertTrue(created_ex.is_custom)
      
        
    def test_user_cannot_delete_other_users_exercises(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse('exercise_detail', args=[self.user2_ex.id])
        response = self.client.delete(url)
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Exercise.objects.filter(id=self.user2_ex.id).exists())
  
            
class JWTAuthTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='jwtuser', password='password123')
        self.token_url = reverse('token_obtain_pair')
        self.refresh_url = reverse('token_refresh')
        self.blacklist_url = reverse('token_blacklist')        

    def test_login_and_access_protected_endpoint(self):
        # 1. Log in with credentials to get tokens
        response = self.client.post(self.token_url, {
            'username': 'jwtuser',
            'password': 'password123',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        
        # 2. Attach the Bearer token and call a protected endpoint
        access_token = response.data['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')
        protected_response = self.client.get(reverse('exercise_list'))
        self.assertEqual(protected_response.status_code, status.HTTP_200_OK)
        
    def test_refresh_token_rotation(self):
        # 1. Log in to get the initial refresh token
        login_response = self.client.post(self.token_url, {
            'username': 'jwtuser',
            'password': 'password123',
        })
        old_refresh = login_response.data['refresh']
        
        # 2. First refresh: returns new access + new refresh token
        refresh_response = self.client.post(self.refresh_url, {'refresh': old_refresh})
        self.assertEqual(refresh_response.status_code, status.HTTP_200_OK)
        self.assertIn('access', refresh_response.data)
        self.assertIn('refresh', refresh_response.data)
        self.assertNotEqual(refresh_response.data['refresh'], old_refresh)
        
        # 3. Replaying the old refresh token fails because it is blacklisted
        replay_response = self.client.post(self.refresh_url, {'refresh': old_refresh})
        self.assertEqual(replay_response.status_code, status.HTTP_401_UNAUTHORIZED)


    def test_logout_blacklist_refresh_token(self):
        # 1. Log in to get a refresh token
        login_response = self.client.post(self.token_url, {
            'username': 'jwtuser',
            'password': 'password123',
        })        
        refresh_token = login_response.data['refresh']
        
        # 2. Log out by blacklisting the refresh token
        logout_response = self.client.post(self.blacklist_url, {'refresh': refresh_token})
        self.assertEqual(logout_response.status_code, status.HTTP_200_OK)
        
        # 3. Try refreshing with the blacklisted token
        refresh_response = self.client.post(self.refresh_url, {'refresh': refresh_token})
        self.assertEqual(refresh_response.status_code, status.HTTP_401_UNAUTHORIZED)
        
        
class RoutineAPITests(APITestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(username='user1', password='password123')
        self.user2 = User.objects.create_user(username='user2', password='password123')
        
        self.routine1 = WorkOutRoutine.objects.create(
            user=self.user1, title='Push day', notes='Chest and triceps'
        )
        self.routine2 = WorkOutRoutine.objects.create(
            user=self.user2, title='Routine for user2', notes='Leg day'
        )
        
        self.list_url = reverse('routine_list')

    def test_user_only_sees_own_routines(self):
        self.client.force_authenticate(user=self.user1)
        response = self.client.get(self.list_url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned_ids = [item['id'] for item in response.data]
        self.assertIn(self.routine1.id, returned_ids)
        self.assertNotIn(self.routine2.id, returned_ids)
        
    def test_routine_create_success(self):
        self.client.force_authenticate(user=self.user1)
        payload = {'title': 'Pull day', 'notes' : 'Back and biceps'}
        response = self.client.post(self.list_url, payload)
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created_routine = WorkOutRoutine.objects.get(id=response.data['id'])
        self.assertEqual(created_routine.user, self.user1)