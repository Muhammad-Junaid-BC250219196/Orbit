import base64
import os
import time

import requests
from django.core import signing

from .linkedin import cipher
from .networks import GRAPH, PIN, TIK, YT, read


def validate(post, account):
    key = account.platform
    media = post.media
    if media and (
        not media.approved or media.brand_id != post.brand_id or not media.payload
    ):
        return "Choose approved media for this brand."
    if key in ["linkedin", "x"] and media:
        return "This connection accepts text only."
    if key == "x" and len(post.text) > 280:
        return "Shorten the post to 280 characters or less."
    if key == "instagram" and (not media or len(post.text) > 2200):
        return "Instagram requires media and up to 2200 characters."
    if key == "pinterest" and (
        not media or media.kind != "images" or len(post.text) > 800
    ):
        return "Choose an image and up to 800 characters for this pin."
    if key in ["youtube", "tiktok"] and (not media or media.kind != "videos"):
        return "Attach an approved MP4."
    if key == "facebook" and media and media.kind == "videos":
        return "Facebook Pages currently support text and images."
    return ""


def deliver(p):
    a = p.account
    key = a.platform
    token = cipher().decrypt(bytes(a.token)).decode()
    headers = {"Authorization": "Bearer " + token}

    def post(url, **kw):
        r = requests.post(url, headers=headers, timeout=45, **kw)
        r.raise_for_status()
        return r.json()

    if key == "x":
        return post("https://api.x.com/2/tweets", json={"text": p.text})["data"]["id"]
    if key == "facebook":
        if p.media:
            return post(
                f"{GRAPH}/{a.subject}/photos",
                data={"caption": p.text},
                files={"source": ("card.jpg", bytes(p.media.payload), p.media.mime)},
            )["id"]
        return post(f"{GRAPH}/{a.subject}/feed", data={"message": p.text})["id"]
    if key == "pinterest":
        return post(
            PIN + "/pins",
            json=dict(
                board_id=a.destination,
                title=p.text.splitlines()[0][:100],
                description=p.text,
                media_source=dict(
                    source_type="image_base64",
                    content_type=p.media.mime,
                    data=base64.b64encode(p.media.payload).decode(),
                ),
            ),
        )["id"]
    if key == "instagram":
        signed = signing.dumps([p.pk, p.version, p.media_id], salt="instagram")
        url = os.environ["PUBLIC_URL"].rstrip("/") + "/share/" + signed + "/"
        params = dict(caption=p.text)
        if p.media.kind == "videos":
            params.update(media_type="REELS", video_url=url)
        else:
            params.update(image_url=url)
        container = post(f"{GRAPH}/{a.subject}/media", data=params)["id"]
        for _ in range(12):
            status = read(f"{GRAPH}/{container}", token, fields="status_code")[
                "status_code"
            ]
            if status == "FINISHED":
                return post(
                    f"{GRAPH}/{a.subject}/media_publish",
                    data={"creation_id": container},
                )["id"]
            if status != "IN_PROGRESS":
                break
            time.sleep(4)
        raise ValueError("Container not ready")
    if key == "youtube":
        r = requests.post(
            YT.replace("/youtube/", "/upload/youtube/") + "/videos",
            params=dict(uploadType="resumable", part="snippet,status"),
            headers={**headers, "X-Upload-Content-Type": "video/mp4"},
            json=dict(
                snippet=dict(title=p.text.splitlines()[0][:100], description=p.text),
                status=dict(privacyStatus="public"),
            ),
            timeout=20,
        )
        r.raise_for_status()
        url = r.headers["Location"]
        if not url.startswith("https://www.googleapis.com/"):
            raise ValueError()
        upload = requests.put(
            url,
            data=bytes(p.media.payload),
            headers={**headers, "Content-Type": "video/mp4"},
            timeout=60,
        )
        upload.raise_for_status()
        return upload.json()["id"]
    if key == "tiktok":
        n = len(p.media.payload)
        info = post(
            TIK + "/post/publish/inbox/video/init/",
            json={
                "source_info": dict(
                    source="FILE_UPLOAD",
                    video_size=n,
                    chunk_size=n,
                    total_chunk_count=1,
                )
            },
        )["data"]
        upload = requests.put(
            info["upload_url"],
            headers={
                "Content-Type": "video/mp4",
                "Content-Range": f"bytes 0-{n - 1}/{n}",
            },
            data=bytes(p.media.payload),
            timeout=60,
        )
        upload.raise_for_status()
        return info["publish_id"]
    raise ValueError("Unsupported channel")
