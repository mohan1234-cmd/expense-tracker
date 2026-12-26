import csv
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import BudgetForm, ExpenseFilterForm, ExpenseForm
from .models import Budget, Expense



def sign_up(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    form = UserCreationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect('dashboard')
    return render(request, 'registration/signup.html', {'form': form})


@login_required
def dashboard(request):
    today = timezone.localdate()
    previous_month = today.replace(day=1) - timedelta(days=1)
    expenses = Expense.objects.filter(user=request.user)
    month_expenses = expenses.filter(date__year=today.year, date__month=today.month)
    previous_month_total = expenses.filter(
        date__year=previous_month.year,
        date__month=previous_month.month,
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    month_total = month_expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    spending_change_percent = None
    if previous_month_total:
        spending_change_percent = (
            (month_total - previous_month_total) / previous_month_total * 100
        ).quantize(Decimal('0.1'))
    budgets = list(Budget.objects.filter(
        user=request.user,
        month__year=today.year,
        month__month=today.month,
    ))
    spent_by_category = {
        item['category']: item['total']
        for item in month_expenses.values('category').annotate(total=Sum('amount'))
    }
    for budget in budgets:
        budget.spent = spent_by_category.get(budget.category, Decimal('0.00'))
        budget.remaining = budget.amount - budget.spent
        budget.percent = min(int(budget.spent / budget.amount * 100), 100)
        budget.exceeded = budget.spent > budget.amount
        budget.over_by = budget.spent - budget.amount
    context = {
        'month_total': month_total,
        'previous_month_total': previous_month_total,
        'spending_change_percent': spending_change_percent,
        'month_count': month_expenses.count(),
        'expense_count': expenses.count(),
        'recent_expenses': expenses[:5],
        'budgets': budgets,
        'category_totals': month_expenses.values('category').annotate(
            total=Sum('amount'),
            count=Count('id'),
        ).order_by('-total')[:5],
    }
    return render(request, 'expenses/dashboard.html', context)


def _filtered_expenses(request):
    form = ExpenseFilterForm(request.GET or None, user=request.user)
    expenses = Expense.objects.filter(user=request.user)
    if form.is_valid():
        search = form.cleaned_data.get('search')
        category = form.cleaned_data.get('category')
        sort_by = form.cleaned_data.get('sort_by')
        min_amount = form.cleaned_data.get('min_amount')
        max_amount = form.cleaned_data.get('max_amount')
        start_date = form.cleaned_data.get('start_date')
        end_date = form.cleaned_data.get('end_date')
        if search:
            expenses = expenses.filter(title__icontains=search)
        if category:
            expenses = expenses.filter(category=category)
        sort_fields = {
            'newest': ('-date', '-created_at'),
            'oldest': ('date', 'created_at'),
            'amount_high': ('-amount', '-date', '-created_at'),
            'amount_low': ('amount', '-date', '-created_at'),
        }
        if sort_by in sort_fields:
            expenses = expenses.order_by(*sort_fields[sort_by])
        if min_amount is not None:
            expenses = expenses.filter(amount__gte=min_amount)
        if max_amount is not None:
            expenses = expenses.filter(amount__lte=max_amount)
        if start_date:
            expenses = expenses.filter(date__gte=start_date)
        if end_date:
            expenses = expenses.filter(date__lte=end_date)
    return form, expenses


@login_required
def expense_list(request):
    form, expenses = _filtered_expenses(request)
    total = expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    page_obj = Paginator(expenses, 25).get_page(request.GET.get('page'))
    query_params = request.GET.copy()
    query_params.pop('page', None)
    return render(request, 'expenses/expense_list.html', {
        'expenses': page_obj.object_list,
        'page_obj': page_obj,
        'filter_form': form,
        'query_string': query_params.urlencode(),
        'total': total,
    })


@login_required
def expense_export(request):
    _, expenses = _filtered_expenses(request)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="expenses.csv"'
    writer = csv.writer(response)
    writer.writerow(['Title', 'Amount', 'Category', 'Date', 'Notes'])
    for expense in expenses:
        text_values = [expense.title, expense.category, expense.notes]
        safe_values = [
            "'" + value if value.lstrip(' \t\r\n').startswith(('=', '+', '-', '@')) else value
            for value in text_values
        ]
        writer.writerow([
            safe_values[0],
            expense.amount,
            safe_values[1],
            expense.date.isoformat(),
            safe_values[2],
        ])
    return response


@login_required
def expense_create(request):
    form = ExpenseForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        expense = form.save(commit=False)
        expense.user = request.user
        expense.save()
        return redirect('expense_list')
    return render(request, 'expenses/expense_form.html', {
        'form': form,
        'heading': 'Add expense',
    })


@login_required
def expense_update(request, pk):
    expense = get_object_or_404(Expense, pk=pk, user=request.user)
    form = ExpenseForm(request.POST or None, instance=expense)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('expense_list')
    return render(request, 'expenses/expense_form.html', {
        'form': form,
        'heading': 'Edit expense',
    })


@login_required
def budget_list(request):
    today = timezone.localdate()
    budgets = list(Budget.objects.filter(user=request.user))
    spending = {
        (item['category'], item['date__year'], item['date__month']): item['total']
        for item in Expense.objects.filter(user=request.user).values(
            'category', 'date__year', 'date__month'
        ).annotate(total=Sum('amount'))
    }
    for budget in budgets:
        budget.spent = spending.get(
            (budget.category, budget.month.year, budget.month.month),
            Decimal('0.00'),
        )
        budget.remaining = budget.amount - budget.spent
        budget.percent = min(int(budget.spent / budget.amount * 100), 100)
        budget.exceeded = budget.spent > budget.amount
        budget.over_by = budget.spent - budget.amount
    return render(request, 'expenses/budget_list.html', {
        'budgets': budgets,
        'today': today,
    })


@login_required
def budget_create(request):
    form = BudgetForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        budget = form.save(commit=False)
        budget.user = request.user
        budget.save()
        return redirect('budget_list')
    return render(request, 'expenses/budget_form.html', {
        'form': form,
        'heading': 'Set a monthly budget',
    })


@login_required
def budget_update(request, pk):
    budget = get_object_or_404(Budget, pk=pk, user=request.user)
    form = BudgetForm(request.POST or None, instance=budget, user=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('budget_list')
    return render(request, 'expenses/budget_form.html', {
        'form': form,
        'heading': 'Edit monthly budget',
    })


@login_required
@require_POST
def budget_delete(request, pk):
    budget = get_object_or_404(Budget, pk=pk, user=request.user)
    budget.delete()
    return redirect('budget_list')


@login_required
@require_POST
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk, user=request.user)
    expense.delete()
    return redirect('expense_list')
