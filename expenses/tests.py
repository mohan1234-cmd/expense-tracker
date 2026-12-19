from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal

from .forms import ExpenseForm
from .models import Expense


class ExpenseSystemTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username='alice', password='safe-password-123')
        self.other_user = user_model.objects.create_user(username='bob', password='safe-password-456')
        self.expense = Expense.objects.create(
            user=self.user,
            title='Groceries',
            amount='42.50',
            category='Food',
            date=timezone.localdate(),
        )

    def test_dashboard_requires_login_and_shows_user_totals(self):
        response = self.client.get(reverse('dashboard'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('dashboard')}")

        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['month_total'], Decimal('42.50'))

    def test_expense_crud_is_limited_to_owner(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('expense_create'), {
            'title': 'Bus',
            'amount': '3.25',
            'category': 'Transport',
            'date': timezone.localdate().isoformat(),
            'notes': '',
        })
        self.assertRedirects(response, reverse('expense_list'))
        self.assertTrue(Expense.objects.filter(user=self.user, title='Bus').exists())

        response = self.client.get(reverse('expense_update', args=[self.expense.pk]))
        self.assertEqual(response.status_code, 200)
        response = self.client.post(reverse('expense_update', args=[self.expense.pk]), {
            'title': 'Weekly groceries',
            'amount': '45.00',
            'category': 'Food',
            'date': timezone.localdate().isoformat(),
            'notes': '',
        })
        self.assertRedirects(response, reverse('expense_list'))
        self.expense.refresh_from_db()
        self.assertEqual(self.expense.title, 'Weekly groceries')

        response = self.client.post(reverse('expense_delete', args=[self.expense.pk]))
        self.assertRedirects(response, reverse('expense_list'))
        self.assertFalse(Expense.objects.filter(pk=self.expense.pk).exists())

        self.expense = Expense.objects.create(
            user=self.user,
            title='Private expense',
            amount='10.00',
            category='Other',
            date=timezone.localdate(),
        )
        self.client.force_login(self.other_user)
        self.assertEqual(
            self.client.get(reverse('expense_update', args=[self.expense.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse('expense_delete', args=[self.expense.pk])).status_code,
            404,
        )

    def test_expense_list_filters_by_search_category_and_date(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        Expense.objects.create(
            user=self.other_user,
            title='Private bus',
            amount='20.00',
            category='Transport',
            date=yesterday,
        )
        Expense.objects.create(
            user=self.user,
            title='Bus ticket',
            amount='5.00',
            category='Transport',
            date=yesterday,
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse('expense_list'), {
            'search': 'Bus',
            'category': 'Transport',
            'start_date': yesterday.isoformat(),
            'end_date': yesterday.isoformat(),
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['expenses'].values_list('title', flat=True)), ['Bus ticket'])

    def test_expense_amount_must_be_positive(self):
        form = ExpenseForm(data={
            'title': 'Invalid',
            'amount': '0',
            'category': 'Other',
            'date': timezone.localdate().isoformat(),
            'notes': '',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('amount', form.errors)

    def test_signup_creates_authenticated_user(self):
        response = self.client.post(reverse('signup'), {
            'username': 'new-user',
            'password1': 'VeryStrongPass123!',
            'password2': 'VeryStrongPass123!',
        })
        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(get_user_model().objects.filter(username='new-user').exists())
