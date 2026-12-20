
from django import forms
from .models import Discount


class DiscountForm(forms.ModelForm):

    start_date = forms.DateTimeField(
        input_formats=['%Y-%m-%dT%H:%M'],
        widget=forms.DateTimeInput(
            attrs={'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M'
        )
    )

    end_date = forms.DateTimeField(
        input_formats=['%Y-%m-%dT%H:%M'],
        widget=forms.DateTimeInput(
            attrs={'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M'
        )
    )

    class Meta:
        model = Discount
        fields = [
            'product',
            'discount_type',
            'discount_value',
            'start_date',
            'end_date',
            'is_active',
        ]

        widgets = {
            'discount_value': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'step': '0.01',
                    'min': '0.01',
                }
            ),
        }

    def clean(self):
        cleaned_data = super().clean()

        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        discount_type = cleaned_data.get('discount_type')
        discount_value = cleaned_data.get('discount_value')

        if start_date and end_date and end_date <= start_date:
            self.add_error(
                'end_date',
                'End date must be later than start date.'
            )

        if discount_type == 'percentage' and discount_value is not None:
            if discount_value > 100:
                self.add_error(
                    'discount_value',
                    'Percentage discount cannot exceed 100%.'
                )

        return cleaned_data
