from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F

from .models import ExpenseContribution, Payment, WalletTopUp, money, wallet_balance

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
            if commit and self.player is not None:
                self._save_wallet_payment(payment)
                return payment
        if commit:
            payment.save()
        return payment

    def _save_wallet_payment(self, payment):
        """Confirm a wallet payment only if the balance still covers it.

        clean() and save() are separate, so two overlapping requests can both
        pass clean() before either insert. SQLite cannot SELECT FOR UPDATE.
        Updating the user row takes the write lock before the balance is read
        again; the other request waits, then sees the payment that was just saved.
        """
        with transaction.atomic():
            User.objects.filter(pk=self.player.pk).update(last_login=F("last_login"))
            balance = wallet_balance(self.player)
            if money(payment.amount) > balance:
                raise ValidationError(
                    f"Недостаточно средств в кошельке. Доступно: {balance}"
                )
            payment.save()

    def clean(self):
        cleaned = super().clean()
        method = cleaned.get("method")
        amount = cleaned.get("amount")
        if method == Payment.Method.WALLET and amount and self.player:
            balance = wallet_balance(self.player)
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
        fields = ["amount", "method", "paid_on", "comment"]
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
