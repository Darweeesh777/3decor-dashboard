from decimal import Decimal, InvalidOperation

from django import forms

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")


class MoneyField(forms.DecimalField):
    """Accepts 1,500,000 / ١٬٥٠٠٬٠٠٠ / 1500000.50 and shows the value with thousands separators."""

    def __init__(self, **kwargs):
        kwargs.setdefault("max_digits", 14)
        kwargs.setdefault("decimal_places", 2)
        kwargs.setdefault("min_value", Decimal("0.01"))
        kwargs.setdefault("widget", forms.TextInput(attrs={"inputmode": "decimal", "dir": "ltr", "class": "money", "autocomplete": "off"}))
        kwargs.setdefault("error_messages", {"invalid": "أدخل مبلغًا صحيحًا بالأرقام.", "min_value": "المبلغ يجب أن يكون أكبر من صفر."})
        super().__init__(**kwargs)
        self.localize = False

    def to_python(self, value):
        if isinstance(value, str):
            value = value.translate(AR_DIGITS).replace(",", "").replace("٬", "").replace(" ", "").strip()
        return super().to_python(value)

    def prepare_value(self, value):
        try:
            d = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError):
            return value
        return f"{d:,.0f}" if d == d.to_integral_value() else f"{d:,.2f}"


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)
