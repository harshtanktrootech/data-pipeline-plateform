from django import forms
from pipelines.models import Pipeline, SOURCE_TABLE_MAP, get_available_data_files


class PipelineCreateForm(forms.ModelForm):
    source = forms.ChoiceField(
        choices=get_available_data_files,
        widget=forms.Select(attrs={
            "class": "form-select",
            "id": "id_source",
        }),
    )

    status = forms.ChoiceField(
        choices=Pipeline.STATUS_CHOICES,
        widget=forms.Select(attrs={
            "class": "form-select",
            "id": "id_status",
        }),
        initial="active",
    )

    class Meta:
        model = Pipeline
        fields = ["name", "source", "status", "description"]
        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Employee Pipeline",
                "id": "id_name",
            }),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 2,
                "placeholder": "Optional pipeline notes...",
                "id": "id_description",
            }),
        }

    def clean_source(self):
        source = self.cleaned_data.get("source")
        if not source or source not in SOURCE_TABLE_MAP:
            raise forms.ValidationError("Please select a valid dataset file from the dropdown.")
        return source
