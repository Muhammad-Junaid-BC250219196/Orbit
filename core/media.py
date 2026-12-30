import base64, uuid
from django.core.files.base import ContentFile


def generate(j, call):
    data = call(
        "images/generations",
        dict(
            model="gpt-image-1",
            prompt=j.prompt + " Style: " + j.brand.visual_guidelines,
        ),
    ).json()
    save(j, base64.b64decode(data["data"][0]["b64_json"]), "png")


def save(j, data, ext):
    if not data:
        raise ValueError()
    j.asset.save(f"{uuid.uuid4()}.{ext}", ContentFile(data), save=False)
    j.state = "Complete"
