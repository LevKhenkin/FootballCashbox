from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Sum

from .models import ExpenseContribution, Payment, WalletTopUp, money

User = get_user_model()


class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["amount", "method", "paid_on", "comment"]
        widgets = {
            "paid_on": forms.DateInput(attrs={"type": "date"}),
            "comment": forms.TextInput(attrs={"placeholder": "Например: перевёл на карту"}),
        }

    def __init__(self, *args, game=None, player=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.game = game
        self.player = player
        if game is not None and not self.initial.get("amount"):
            debt = game.debt_of(player) if player is not None else game.share_per_player
            if debt:
                self.fields["amount"].initial = debt

    def save(self, commit=True):
        payment = super().save(commit=False)
        if self.game is not None:
            payment.game = self.game
        if self.player is not None:
            payment.player = self.player
        # If paying from wallet, confirm immediately (funds are already confirmed).
        if payment.method == Payment.Method.WALLET:
            payment.status = Payment.Status.CONFIRMED
        if commit:
            payment.save()
        return payment

    def clean(self):
        cleaned = super().clean()
        method = cleaned.get("method")
        amount = cleaned.get("amount")
        if method == Payment.Method.WALLET and amount and self.player:
            confirmed_topups = (
                WalletTopUp.objects.filter(
                    player=self.player, status=WalletTopUp.Status.CONFIRMED
                ).aggregate(total=Sum("amount"))["total"]
                or 0
            )
            spent = (
                Payment.objects.filter(
                    player=self.player,
                    status=Payment.Status.CONFIRMED,
                    method=Payment.Method.WALLET,
                ).aggregate(total=Sum("amount"))["total"]
                or 0
            )
            balance = money(confirmed_topups - spent)
            if money(amount) > balance:
                raise forms.ValidationError(
                    f"Недостаточно средств в кошельке. Доступно: {balance}"
                )
        return cleaned


class ExpenseContributionForm(forms.ModelForm):
    class Meta:
        model = ExpenseContribution
        fields = ["amount", "method", "paid_on", "comment"]
        widgets = {
            "paid_on": forms.DateInput(attrs={"type": "date"}),
            "comment": forms.TextInput(attrs={"placeholder": "Например: перевёл на карту"}),
        }

    def __init__(self, *args, expense=None, player=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.expense = expense
        self.player = player
        if expense is not None and not self.initial.get("amount"):
            if expense.remaining_total:
                self.fields["amount"].initial = expense.remaining_total

    def save(self, commit=True):
        contribution = super().save(commit=False)
        if self.expense is not None:
            contribution.expense = self.expense
        if self.player is not None:
            contribution.player = self.player
        if commit:
            contribution.save()
        return contribution


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "username"]
        labels = {
            "first_name": "Имя",
            "last_name": "Фамилия",
            "email": "Email",
            "username": "Логин",
        }
        widgets = {
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "username": forms.TextInput(attrs={"autocomplete": "username"}),
        }

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip()
        return email


class WalletTopUpForm(forms.ModelForm):
    class Meta:
        model = WalletTopUp
        fields = ["month", "amount", "method", "paid_on", "comment"]
        widgets = {
            "paid_on": forms.DateInput(attrs={"type": "date"}),
            "comment": forms.TextInput(attrs={"placeholder": "Например: перевёл на карту"}),
        }

    def __init__(self, *args, player=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.player = player

    def save(self, commit=True):
        topup = super().save(commit=False)
        if self.player is not None:
            topup.player = self.player
        if commit:
            topup.save()
        return topup
