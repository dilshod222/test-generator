import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password


def check_username(value, current=None):
    username = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9_.]{3,30}", username):
        raise forms.ValidationError("Login 3–30 belgi: lotin harflari, raqam, nuqta yoki _.")
    if get_user_model().objects.filter(username__iexact=username).exclude(pk=getattr(current, "pk", None)).exists():
        raise forms.ValidationError("Bu login band. Boshqasini tanlang.")
    return username


def check_password_strength(password, username):
    try:
        validate_password(password, get_user_model()(username=username))
    except forms.ValidationError:
        raise forms.ValidationError(
            "Parol kamida 8 belgi bo‘lsin. Faqat raqam yoki juda oddiy so‘z bo‘lmasin.") from None


class RegisterForm(forms.Form):
    full_name = forms.CharField(max_length=150, error_messages={"required": "Ismingizni yozing."})
    username = forms.CharField(max_length=30, error_messages={
        "required": "Login yozing.", "max_length": "Login 30 belgidan oshmasin."})
    password = forms.CharField(max_length=128, strip=False, error_messages={"required": "Parol yozing."})
    password2 = forms.CharField(max_length=128, strip=False, error_messages={"required": "Parolni takrorlang."})

    def clean_username(self):
        return check_username(self.cleaned_data["username"])

    def clean(self):
        data = super().clean()
        password = data.get("password")
        if password and data.get("password2") and password != data["password2"]:
            self.add_error("password2", "Parollar bir xil emas.")
        if password:
            try:
                check_password_strength(password, data.get("username", ""))
            except forms.ValidationError as error:
                self.add_error("password", error)
        return data
