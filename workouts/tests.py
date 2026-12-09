from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from .models import Exercise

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
            