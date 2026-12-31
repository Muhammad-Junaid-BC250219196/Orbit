# Orbit setup and go-live checklist

Production runs at https://orbit-solutions-sigma.vercel.app/ . Sign in as a workspace owner. Choose the correct workspace and brand first. Use test accounts and review provider terms before connecting real channels.

## First reel without API keys

1. In Profiles choose Post as myself for personal branding or Post for a business. Personal setup requires only a public name and professional niche. Existing business profiles are preserved. Each workspace can add one personal profile alongside its business allowance. Use Posting as to switch. Accounts, posts and research belong to the selected profile. Team access, quotas, provider credentials and publishing pause are shared within the workspace.
2. Open AI research. Type a narrow public search phrase with a market name. Search sends that phrase to Google News. The feed uses US English, covers the last week and ranks up to 12 stories by word overlap, recency and repeated terms. This is news coverage, not social engagement measurement.
3. Select Prepare one new reel and caption for review. Enable daily refresh for recurring searches. Re-submit without the checkboxes to stop. The daily task selects an unused headline and creates a sourced English caption and three silent scenes. If no fresh result is available, it creates nothing.
4. In Approval center, read the original article, verify facts and usage rights, and preview both caption and video. Return to drafts for changes or approve. Changes invalidate approval. To create a separate version for another network use Copy for another channel and submit again.
5. Connect an eligible account in Social accounts. The workspace owner chooses the exact account and UTC time for each approved post in Content calendar. Resume delivery in Overview when ready. Scheduling authorizes public delivery at or after that time. Pausing blocks new claims. Already claimed sends can finish.
6. On the current Vercel plan a protected cron checks around 06:00 UTC daily, with up to five due deliveries, eight brand searches and two queued AI jobs per invocation. Use Publish due posts now for an earlier check. For minute-level checks run python manage.py worker every minute with the same protected database and secrets on an always-on worker. Never retry a Check delivery or Sending record until verified at the provider.

Image studio and Video studio also offer custom silent story cards and MP4s with Latin-script captions. Use up to six scenes, one per line. The current cap is 3.8 MB per generated file and ten manual branded renders per brand per rolling day. Binary media is stored privately in PostgreSQL. Monitor storage, especially on the free tier. The render limit is separate from the monthly AI request allowance.

## AI credentials

Owners can save an encrypted [Groq](https://console.groq.com/keys) or [OpenAI](https://platform.openai.com/api-keys) API key in AI providers. Workspace editors can use that quota. The app sends brand context, instructions and relevant source material to the chosen provider. Requests can cost money. The key is saved without testing it. Use a controlled prompt and Run or check now to verify. Do not post keys in chat or Git. Groq uses news headlines for research. OpenAI uses Responses web search. Both can write a script for the text reel renderer. Image generation and generative footage require separate supported OpenAI model access. The configured video model may be unavailable. Daily headline templates do not invoke paid AI.

## Social developer apps

Add the listed variables in the Orbit project's Vercel Production environment. Use https://orbit-solutions-sigma.vercel.app as the origin for each exact callback path. Redeploy the latest Orbit commit after changing environment variables. Request only the scopes in core/networks.py or core/linkedin.py. Each owner then consents through Social accounts. Developer review, account type, region and API plan may restrict access.

| App console | Vercel variables | Redirect path | Supported submission |
|---|---|---|---|
| [Meta](https://developers.facebook.com/apps/) | META_ID, META_SECRET | /oauth/facebook/ and /oauth/instagram/ | Facebook Page text or image. Instagram professional account linked to Page, JPEG or MP4 Reel |
| [Google Cloud](https://console.cloud.google.com/apis/credentials) | GOOGLE_ID, GOOGLE_SECRET | /oauth/youtube/ | Enable YouTube Data API v3. MP4 upload. Audit may restrict to private |
| [LinkedIn](https://www.linkedin.com/developers/apps) | LI_ID, LI_SECRET, LI_VERSION (supported YYYYMM) | /oauth/linkedin/ | OpenID Connect and Share on LinkedIn, member text only |
| [X](https://developer.x.com/) | X_ID, X_SECRET | /oauth/x/ | OAuth 2 confidential web client, text up to 280 characters |
| [TikTok](https://developers.tiktok.com/) | TIKTOK_ID, TIKTOK_SECRET | /oauth/tiktok/ | Content Posting API video.upload, creator completes posting and caption in TikTok |
| [Pinterest](https://developers.pinterest.com/) | PINTEREST_ID, PINTEREST_SECRET | /oauth/pinterest/ | Image pins to public boards |

Open /connect/ and choose the platform. Enter your profile URL. If setup is pending, the saved URL can be reused later. When enabled, the private authorization link lasts 15 minutes and requires the same Orbit owner account on the receiving device. Approve on the platform and confirm the returned identity. Only one selected destination is saved. Meta and Pinterest currently show eligible options from the first results page. LinkedIn and TikTok may return only a display name, so verify it carefully. Optional bio import and notes inform future drafts. No post is created by this flow. Each board counts separately. Disconnect removes the local credential. Revoke platform access in the provider console. A Submitted status is not proof of public visibility. No provider tokens or developer app secrets are included here.

## Stripe

Use [Stripe Dashboard](https://dashboard.stripe.com/) in test mode first. Configure STRIPE_KEY, STRIPE_WEBHOOK_SECRET and the selected recurring price IDs PRICE_STARTER, PRICE_PRO, PRICE_AGENCY or PRICE_ENTERPRISE. Set the customer portal and subscribe https://orbit-solutions-sigma.vercel.app/stripe/ to customer.subscription.created, customer.subscription.updated and customer.subscription.deleted. Checkout creates a linked customer. Only verified subscription events change the plan. Validate price, currency, tax rules, sandbox checkout and cancellation before accepting payments. One active subscription per workspace is assumed.

## Deployment

PUBLIC_URL, LI_CALLBACK, TOKEN_KEY, CRON_SECRET and LIVE_PUBLISH are configured on production. Keep TOKEN_KEY stable and backed up. Rotation requires migrating existing credentials. Each workspace starts paused. The production deployment was made via CLI from the Orbit checkout. The Vercel Git link still targets orbit-solutions. Grant Vercel GitHub app access to Orbit and switch the link before relying on automated deployments. Avoid deploying the older repository over this version.

## Guided setup

Open Social accounts → Complete setup on any channel. Choose the administrator instructions only if you manage Orbit's deployment. Copy the callback address, complete the provider checklist and check configuration after redeploying. The check detects missing variables. Only actual OAuth consent confirms a working connection.

Try it now prepares a draft for review without platform authorization. Confirming a new account offers first-draft preparation by default. The public search topic goes to Google News. Optional daily preparation replaces the active profile's previous daily topic and format. Change it in AI research. Reauthorization does not trigger duplicate drafts. No setup action grants permission to automatically publish unreviewed posts.
