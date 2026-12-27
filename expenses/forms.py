from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Budget, Expense


class SignUpForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Username'
        self.fields['username'].help_text = 'Choose a unique username for your account.'
        self.fields['username'].widget.attrs.update({
            'autocomplete': 'username',
            'placeholder': 'e.g. ahmed123',
        })
        self.fields['password1'].label = 'Password'
        self.fields['password1'].help_text = (
            'Use at least 8 characters and avoid a common password.'
        )
        self.fields['password1'].widget.attrs.update({
            'autocomplete': 'new-password',
            'placeholder': 'Create a strong password',
        })
        self.fields['password2'].label = 'Confirm password'
        self.fields['password2'].help_text = 'Enter the same password again.'
        self.fields['password2'].widget.attrs.update({
            'autocomplete': 'new-password',
            'placeholder': 'Repeat your password',
        })


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ['title', 'amount', 'category', 'date', 'notes']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'amount': forms.NumberInput(attrs={'min': '0.01', 'step': '0.01'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_amount(self):
        amount = self.cleaned_data['amount']
        if amount <= 0:
            raise forms.ValidationError('Amount must be greater than zero.')
        return amount


class ExpenseFilterForm(forms.Form):
    search = forms.CharField(required=False, label='Search')
    category = forms.ChoiceField(required=False)
    sort_by = forms.ChoiceField(
        required=False,
        label='Sort by',
        initial='newest',
        choices=[
            ('newest', 'Newest first'),
            ('oldest', 'Oldest first'),
            ('amount_high', 'Highest amount'),
            ('amount_low', 'Lowest amount'),
        ],
    )
    min_amount = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
        label='Minimum amount',
    )
    max_amount = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
        label='Maximum amount',
    )
    start_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='From',
    )
    end_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='To',
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        categories = Expense.objects.filter(user=user).values_list(
            'category', flat=True
        ).distinct().order_by('category')
        self.fields['category'].choices = [('', 'All categories')] + [
            (category, category) for category in categories
        ]

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        min_amount = cleaned_data.get('min_amount')
        max_amount = cleaned_data.get('max_amount')
        if start_date and end_date and start_date > end_date:
            self.add_error('end_date', 'End date must be on or after the start date.')
        if min_amount is not None and max_amount is not None and min_amount > max_amount:
            self.add_error('max_amount', 'Maximum amount must be at least the minimum amount.')
        return cleaned_data


class BudgetForm(forms.ModelForm):
    class Meta:
        model = Budget
        fields = ['category', 'amount', 'month']
        widgets = {
            'month': forms.DateInput(
                format='%Y-%m',
                attrs={'type': 'month'},
            ),
            'amount': forms.NumberInput(attrs={'min': '0.01', 'step': '0.01'}),
        }

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields['month'].input_formats = ['%Y-%m', '%Y-%m-%d']

    def clean_amount(self):
        amount = self.cleaned_data['amount']
        if amount <= 0:
            raise forms.ValidationError('Budget must be greater than zero.')
        return amount

    def clean(self):
        cleaned_data = super().clean()
        category = cleaned_data.get('category')
        month = cleaned_data.get('month')
        if category and month:
            duplicate = Budget.objects.filter(
                user=self.user,
                category__iexact=category,
                month__year=month.year,
                month__month=month.month,
            )
            if self.instance.pk:
                duplicate = duplicate.exclude(pk=self.instance.pk)
            if duplicate.exists():
                self.add_error('category', 'A budget already exists for this category and month.')
        return cleaned_data
