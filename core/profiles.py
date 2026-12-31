from django import forms

from .models import Brand


class BusinessForm(forms.ModelForm):
    class Meta:
        model = Brand
        exclude = ["space", "personal"]
        labels = {
            "name": "Business name",
            "industry": "Industry or niche",
            "products": "Products or services",
            "profiles": "Social profile links",
        }


class PersonalForm(forms.ModelForm):
    class Meta:
        model = Brand
        fields = [
            "name",
            "industry",
            "products",
            "audience",
            "voice",
            "languages",
            "objectives",
            "profiles",
            "website",
            "visual_guidelines",
            "knowledge",
        ]
        labels = {
            "name": "Your public name",
            "industry": "Professional niche",
            "products": "Expertise and topics",
            "audience": "Who do you want to reach?",
            "voice": "Writing style",
            "languages": "Posting languages",
            "objectives": "Career or creator goals",
            "profiles": "Public profile links",
            "website": "Portfolio URL",
            "visual_guidelines": "Visual style",
            "knowledge": "Your bio and experience",
        }
        help_texts = {
            "name": "Shown on your story cards and reels.",
            "industry": "Used for topic searches. For example, software engineering or digital marketing.",
            "profiles": "For context only. Use Social accounts to authorize posting.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, field in self.fields.items():
            if key not in ("name", "industry"):
                field.required = False
                field.label = f"{field.label} (optional)"
        self.fields["industry"].widget.attrs["placeholder"] = "e.g. Product design"
