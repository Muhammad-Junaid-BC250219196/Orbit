import base64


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
    if len(data) > 3800000:
        raise ValueError("Asset exceeds delivery limit")
    j.payload = data
    j.mime = {"mp4": "video/mp4", "png": "image/png", "jpg": "image/jpeg"}[ext]
    j.state = "Complete"


def video(j, call):
    if not j.remote:
        info = call(
            "videos",
            dict(model="sora-2", prompt=j.prompt, seconds="4", size="720x1280"),
        ).json()
        j.remote = info["id"]
    else:
        info = call("videos/" + j.remote).json()
    if info["status"] == "completed":
        save(j, call("videos/" + j.remote + "/content").content, "mp4")
    elif info["status"] in ["queued", "in_progress"]:
        j.state = "Polling"
    else:
        raise ValueError()
