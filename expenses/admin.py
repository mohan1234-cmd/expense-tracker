from django.contrib import admin

from .models import Budget, Expense


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'amount', 'category', 'date')
    list_filter = ('category', 'date')
    search_fields = ('title', 'category', 'user__username')


@admin.register(Budget)
class BudgetAdmin(admin.ModelAdmin):
    list_display = ('category', 'user', 'amount', 'month')
    list_filter = ('month', 'category')
    search_fields = ('category', 'user__username')
