import os

from django.conf import settings
from django.shortcuts import render
from django.views.decorators.cache import never_cache

from .billing import limits
from .connections import platforms
from .setup import guides

pages = {
    "features": (
        "Features",
        "From a first idea to a scheduled post",
        "Explore the tools inside your workspace.",
    ),
    "channels": (
        "Channels",
        "Connect your channels",
        "Choose a network to see which account you need and how to grant access.",
    ),
    "plans": (
        "Plans",
        "Compare workspace plans",
        "Check your current plan in Billing. External AI providers may charge separately.",
    ),
    "guide": (
        "Getting started",
        "Your first post, step by step",
        "Follow these steps in your dashboard. You can come back through Help & guides at any time.",
    ),
    "help": (
        "Help center",
        "How can we help?",
        "Find answers about access, account connections and publishing.",
    ),
    "about": (
        "About",
        "One workspace for your online presence",
        "Orbit Solutions helps independent creators, businesses and agencies plan social content and decide what goes live.",
    ),
    "privacy": (
        "Privacy",
        "Your data in Orbit",
        "Learn what the workspace stores and when information leaves Orbit.",
    ),
    "terms": (
        "Terms of use",
        "Using Orbit responsibly",
        "These guidelines apply to personal profiles and shared workspaces.",
    ),
}
steps = [
    (
        "Choose your profile",
        "Open Profiles and select Personal for your own professional presence or Business for a brand. Add your niche, audience and preferred tone. A company name is optional for personal work.",
    ),
    (
        "Link an account",
        "In Social accounts, select Connect and paste your profile URL. Follow Complete setup if prompted. Approve access on the network and confirm the correct identity in Orbit.",
    ),
    (
        "Research a topic",
        "Set up a compatible service in AI providers. In AI research, describe your niche and audience. Check dates and verify suggested trends before using them.",
    ),
    (
        "Create your post",
        "Use Content studio for a caption, Image studio for artwork or Video studio for a script and vertical clip. Review the result and save your draft.",
    ),
    (
        "Review and schedule",
        "Check the destination, media and time in Content calendar. Review the post in Approval center. Approve only the final version. Automatic delivery needs a supported connection and a running scheduler.",
    ),
    (
        "Check delivery",
        "Return to the calendar to check publishing status. Use Analytics to review available results before planning the next campaign.",
    ),
]
faq = [
    (
        "Can I use Orbit without a business?",
        "Yes. Choose a personal profile in Profiles and enter your own name and interests.",
    ),
    (
        "Why does my account say URL saved?",
        "A link identifies a profile. Access begins after authorization. If authorization is unavailable, open Complete setup and ask the site administrator to configure the network app. Never share your password or app secret.",
    ),
    (
        "Can I publish to my personal Facebook timeline?",
        "Copy your approved caption and share it manually. Facebook only allows Orbit to publish automatically to eligible Pages.",
    ),
    (
        "Why is my AI draft missing?",
        "Check AI providers for an active key, then check Billing for remaining usage. Open the studio to check queued jobs and provider errors.",
    ),
    (
        "Why is an approved post still waiting?",
        "Check its scheduled time, connection and workspace pause status. If overdue, ask your administrator to check the scheduler before retrying to avoid duplicates.",
    ),
    (
        "How do I get more help?",
        "Contact your workspace owner with the page name, platform and time of the issue. Hide private details in screenshots. For lost access or data removal, contact the administrator who provided your account.",
    ),
]
info = {
    "about": [
        (
            "For individuals",
            "Build a personal profile around your expertise. Keep ideas, drafts and approved posts together even if you share some posts manually.",
        ),
        (
            "For teams",
            "Organize client work by profile, coordinate campaigns on the calendar and use workspace roles to manage review and publishing.",
        ),
    ],
    "privacy": [
        (
            "Workspace data",
            "Orbit stores account details, profile information, drafts, generated media and activity records. Workspace members may access content according to their roles. Session and security cookies support sign-in and form protection.",
        ),
        (
            "Connected services",
            "Orbit stores authorization details for connected accounts. AI requests send relevant inputs to your configured provider. Publishing sends post content to the selected network. Avoid sensitive personal information in prompts.",
        ),
        (
            "Access and removal",
            "Revoke Orbit access in the social network’s app settings. This does not erase stored drafts or published posts. Ask your site administrator to review or remove stored data.",
        ),
    ],
    "terms": [
        (
            "Account access",
            "Use only accounts and media you have permission to manage. Protect your credentials and follow each platform’s rules.",
        ),
        (
            "Content review",
            "Verify claims, usage rights and audience suitability before approving any post. You remain responsible for the content you publish.",
        ),
        (
            "Availability",
            "Features depend on plan limits, provider credentials, platform approval and external service availability. Check delivery status for time-sensitive posts.",
        ),
    ],
}


@never_cache
def public(request, page="home"):
    title, headline, intro = pages.get(page, ("Social media management", "", ""))
    return render(
        request,
        "portal.html",
        dict(
            title=title,
            headline=headline,
            intro=intro,
            page=page,
            pages=list(pages.items()),
            steps=steps,
            faq=faq,
            plans=limits.items(),
            info=info.get(page),
            signup=settings.LOCAL_SIGNUP or os.getenv("PUBLIC_SIGNUP") == "yes",
            channels=[(key, platforms[key][0], guide) for key, guide in guides.items()],
        ),
    )
