import csv
from io import StringIO

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal

from .forms import BudgetForm, ExpenseFilterForm, ExpenseForm
from .models import Budget, Expense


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

    def test_dashboard_compares_spending_with_previous_month(self):
        previous_month = timezone.localdate().replace(day=1) - timedelta(days=1)
        Expense.objects.create(
            user=self.user,
            title='Last month expense',
            amount='20.00',
            category='Food',
            date=previous_month,
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['previous_month_total'], Decimal('20.00'))
        self.assertEqual(response.context['spending_change_percent'], Decimal('112.5'))
        self.assertContains(response, '112.5% more than last month')

    def test_dashboard_handles_no_previous_month_spending(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard'))
        self.assertIsNone(response.context['spending_change_percent'])
        self.assertContains(response, 'No spending last month')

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

    def test_expense_list_filters_by_amount_range(self):
        Expense.objects.create(
            user=self.user,
            title='Coffee',
            amount='4.50',
            category='Food',
            date=timezone.localdate(),
        )
        Expense.objects.create(
            user=self.user,
            title='Dinner',
            amount='85.00',
            category='Food',
            date=timezone.localdate(),
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse('expense_list'), {
            'min_amount': '5.00',
            'max_amount': '50.00',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['expenses'].values_list('title', flat=True)),
            ['Groceries'],
        )

    def test_expense_list_can_sort_by_amount_and_date(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        Expense.objects.create(
            user=self.user,
            title='Small old expense',
            amount='3.00',
            category='Food',
            date=yesterday,
        )
        Expense.objects.create(
            user=self.user,
            title='Large expense',
            amount='90.00',
            category='Food',
            date=timezone.localdate(),
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse('expense_list'), {'sort_by': 'amount_high'})
        self.assertEqual(
            list(response.context['expenses'].values_list('title', flat=True)),
            ['Large expense', 'Groceries', 'Small old expense'],
        )

        response = self.client.get(reverse('expense_list'), {'sort_by': 'oldest'})
        self.assertEqual(
            list(response.context['expenses'].values_list('title', flat=True)),
            ['Small old expense', 'Groceries', 'Large expense'],
        )

    def test_expense_list_ignores_invalid_sort_choice(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('expense_list'), {'sort_by': 'unknown'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['filter_form'].is_valid())
        self.assertEqual(
            list(response.context['expenses'].values_list('title', flat=True)),
            ['Groceries'],
        )

    def test_expense_list_paginates_and_preserves_filters(self):
        for index in range(25):
            Expense.objects.create(
                user=self.user,
                title=f'Other {index}',
                amount='2.00',
                category='Food',
                date=timezone.localdate(),
            )
        self.client.force_login(self.user)
        response = self.client.get(reverse('expense_list'), {
            'category': 'Food',
            'page': '2',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['expenses']), 1)
        self.assertEqual(response.context['page_obj'].number, 2)
        self.assertEqual(response.context['query_string'], 'category=Food')
        self.assertContains(response, 'category=Food&amp;page=1')

    def test_expense_list_invalid_page_falls_back_to_first_page(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('expense_list'), {'page': 'not-a-page'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['page_obj'].number, 1)

    def test_expense_amount_filter_rejects_reversed_range(self):
        form = ExpenseFilterForm(data={
            'min_amount': '50.00',
            'max_amount': '10.00',
        }, user=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('max_amount', form.errors)

    def test_expense_csv_export_is_private_and_uses_filters(self):
        Expense.objects.create(
            user=self.other_user,
            title='Private expense',
            amount='20.00',
            category='Transport',
            date=timezone.localdate(),
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse('expense_export'), {'category': 'Food'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('attachment; filename="expenses.csv"', response['Content-Disposition'])
        rows = list(csv.reader(StringIO(response.content.decode('utf-8'))))
        self.assertEqual(rows[0], ['Title', 'Amount', 'Category', 'Date', 'Notes'])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], 'Groceries')

    def test_expense_csv_export_protects_spreadsheet_formulas(self):
        Expense.objects.create(
            user=self.user,
            title='=HYPERLINK("https://example.com")',
            amount='1.00',
            category='Food',
            date=timezone.localdate(),
            notes='  @SUM(A1:A2)',
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse('expense_export'))
        rows = list(csv.reader(StringIO(response.content.decode('utf-8'))))
        self.assertEqual(rows[1][0], '\'=HYPERLINK("https://example.com")')
        self.assertEqual(rows[1][4], "'  @SUM(A1:A2)")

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
        self.assertIn('_auth_user_id', self.client.session)

    def test_signup_form_has_accessible_labels_and_placeholders(self):
        response = self.client.get(reverse('signup'))
        self.assertContains(response, 'Choose a unique username')
        self.assertContains(response, 'Create a strong password')
        self.assertContains(response, 'Repeat your password')

    def test_budget_progress_warns_when_category_spending_exceeds_limit(self):
        Budget.objects.create(
            user=self.user,
            category='Food',
            amount='30.00',
            month=timezone.localdate(),
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard'))
        budget = response.context['budgets'][0]
        self.assertEqual(budget.month.day, 1)
        self.assertEqual(budget.spent, Decimal('42.50'))
        self.assertEqual(budget.over_by, Decimal('12.50'))
        self.assertTrue(budget.exceeded)
        self.assertContains(response, 'Over budget by 12.50')

    def test_budget_create_and_list_are_private_to_each_user(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('budget_create'), {
            'category': 'Food',
            'amount': '100.00',
            'month': timezone.localdate().strftime('%Y-%m'),
        })
        self.assertRedirects(response, reverse('budget_list'))
        budget = Budget.objects.get(user=self.user, category='Food')
        self.assertEqual(budget.month.day, 1)

        Budget.objects.create(
            user=self.other_user,
            category='Food',
            amount='500.00',
            month=timezone.localdate(),
        )
        response = self.client.get(reverse('budget_list'))
        self.assertEqual(list(response.context['budgets']), [budget])

        self.client.force_login(self.other_user)
        self.assertEqual(
            self.client.get(reverse('budget_update', args=[budget.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse('budget_delete', args=[budget.pk])).status_code,
            404,
        )

    def test_budget_rejects_duplicate_category_and_month(self):
        Budget.objects.create(
            user=self.user,
            category='Food',
            amount='100.00',
            month=timezone.localdate(),
        )
        form = BudgetForm(data={
            'category': 'food',
            'amount': '200.00',
            'month': timezone.localdate().strftime('%Y-%m'),
        }, user=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('category', form.errors)

    def test_budget_form_rejects_zero_or_negative_amount(self):
        form = BudgetForm(data={
            'category': 'Food',
            'amount': '0',
            'month': timezone.localdate().strftime('%Y-%m'),
        }, user=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('amount', form.errors)
