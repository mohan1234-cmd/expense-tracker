from decimal import Decimal

from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import ExpenseFilterForm, ExpenseForm
from .models import Expense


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
    expenses = Expense.objects.filter(user=request.user)
    month_expenses = expenses.filter(date__year=today.year, date__month=today.month)
    context = {
        'month_total': month_expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00'),
        'month_count': month_expenses.count(),
        'expense_count': expenses.count(),
        'recent_expenses': expenses[:5],
        'category_totals': month_expenses.values('category').annotate(
            total=Sum('amount'),
            count=Count('id'),
        ).order_by('-total')[:5],
    }
    return render(request, 'expenses/dashboard.html', context)


@login_required
def expense_list(request):
    form = ExpenseFilterForm(request.GET or None, user=request.user)
    expenses = Expense.objects.filter(user=request.user)
    if form.is_valid():
        search = form.cleaned_data.get('search')
        category = form.cleaned_data.get('category')
        start_date = form.cleaned_data.get('start_date')
        end_date = form.cleaned_data.get('end_date')
        if search:
            expenses = expenses.filter(title__icontains=search)
        if category:
            expenses = expenses.filter(category=category)
        if start_date:
            expenses = expenses.filter(date__gte=start_date)
        if end_date:
            expenses = expenses.filter(date__lte=end_date)
    return render(request, 'expenses/expense_list.html', {
        'expenses': expenses,
        'filter_form': form,
        'total': expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00'),
    })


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
@require_POST
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk, user=request.user)
    expense.delete()
    return redirect('expense_list')
