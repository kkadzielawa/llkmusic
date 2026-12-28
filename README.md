# LLKMusic

A Django-based web portal for blues & jazz guitar/piano learning, containing a blog section, courses registration, and modern, responsive design.

---

## Technical Stack

- **Backend**: Django 5.2 LTS (Python 3.12)
- **Frontend**: HTML5, Vanilla CSS3, Vanilla Javascript
- **Database**: PostgreSQL in Docker, SQLite3 for the non-Docker fallback

---

## Setup and Installation

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. For local Docker development, set `DATABASE_URL` in `.env` to the Compose database host:
   ```env
   DATABASE_URL=postgres://llkmusic:llkmusic@db:5432/llkmusic
   ```
3. Start the stack:
   ```bash
   docker compose up --build
   ```
4. Create an admin user:
   ```bash
   docker compose exec web python manage.py createsuperuser
   ```

## Development

- Run tests:
  ```bash
  docker compose exec web python manage.py test
  ```
- Run checks:
  ```bash
  docker compose exec web python manage.py check
  docker compose exec web python manage.py check --deploy
  ```

If you prefer non-Docker local development, install dependencies with `pip install -r requirements.txt` and run:

```bash
python manage.py migrate
python manage.py runserver
```

## Learning paths and lessons

- `/learn/` is the learning landing page. It lists published learning paths and provides subject, difficulty, and text search filters over published lessons.
- `/learn/<path-slug>/` shows the published lessons in the order set by the path's lesson rows.
- Existing article URLs remain `/blog/<post-slug>/`. Posts can belong to multiple paths without copying their content.
- In Django admin, use **Subjects** to manage the subject catalog, **Learning paths** to create/edit paths and order lessons, and **Blog posts** to set lesson metadata, prerequisites, related lessons, publication state, and path membership.
- The migration seeds the initial subject names. It does not create empty sample paths or assign existing posts to subjects; make those editorial choices in admin before publishing a path.
- A path can be published before it has lessons. Its public page will explain that no published lessons are available yet.

## About and performances

- `/about/` presents the biography and teaching approach already published on the homepage, the existing portrait, and public profile links already used by the site. Influences and performance history are left empty until verified details are added.
- `/performances/` lists published entries and filters by genre and performance type. `/performances/<slug>/` shows a single entry with responsive YouTube and/or audio playback, repertoire details, and links to published lessons.
- In Django admin, edit **About page profile** for biography, musical background, instruments, genres, philosophy, verified influences, performance experience, portrait, and profile links. Create **Performances** entries there, then mark each published; use **Featured** to show it on the homepage.
- Performance uploads accept MP3, WAV, OGG, or WebM audio up to 32 MB and image thumbnails up to 8 MB. YouTube embeds require a secure video URL and use YouTube's privacy-enhanced host. No performance entries are pre-created, so the public page explains the empty state until real media is added.
- Apply the portfolio migrations with `python manage.py migrate`. The initial migration adds the About profile using only existing site copy and profile URLs; blank influences and performance history remain editable in admin.

## Rich lesson authoring

Blog post bodies remain compatible with the existing HTML article field and `/blog/<slug>/` URLs. In Django admin, the article toolbar adds reusable components for notation, guitar tablature, chord and fretboard diagrams, audio and PDF uploads, YouTube embeds, practice and theory callouts, responsive tables, and TeX math.

- Notation and tablature use alphaTex text stored with the article. The **Score** button creates standard notation; **Tablature** creates a tab-only staff. On the article page, alphaTab renders each and supplies play/pause, stop, playback speed, and loop controls. The source remains available in a disclosure for troubleshooting.
- Chord diagrams accept six string positions from low E to high E (for example `x32010`). Fretboard markers use `string:fret:label` entries separated by `|` (for example `6:3:G|5:3:C`).
- The **Table** button asks for a caption, one pipe-separated header line, then one pipe-separated data row per prompt. Leave a row blank to finish.
- Staff users can upload PNG, JPEG, GIF, WebP, MP3, OGG, WAV, WebM, or PDF files up to 16 MB. Upload checks inspect file signatures; images are decoded and dimension checked. PDF and audio downloads are delivered as attachments with `nosniff`.
- Video authoring accepts YouTube links only and emits a privacy-enhanced embed. Server rendering sanitizes saved and legacy HTML, strips scripts and event handlers, and limits iframe hosts to YouTube and Vimeo.
- alphaTab is pinned to 1.9.0 (MPL-2.0). Its bundled Sonivox sound font is Apache-2.0. MathJax 3.2.2 is loaded only on articles that contain TeX delimiters. No additional Python package is required.

Create the local draft demonstration article with:

```bash
python manage.py create_rich_article_demo
```

The command creates an unpublished post at the slug `rich-content-component-demo` and local audio/PDF demo assets. If the database has no user yet, it creates an inactive, non-login demo author for the draft. It refuses to overwrite a published post at that slug and does not publish anything. Open the draft in Django admin and choose **Open staff preview** to see its rendered components. The public URL correctly returns 404 until an admin explicitly publishes it.

## Production

Use `docker-compose.prod.yml` on the DigitalOcean droplet with a populated `.env`:

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

The production stack uses Gunicorn and PostgreSQL behind Caddy. Django's entrypoint collects static assets into a shared volume that Caddy serves at `/static/`; Caddy also serves uploaded media at `/media/`.

Current production values:

- Droplet user: `kkadzielawa`
- App path: `/home/kkadzielawa/llkmusic`
- Production domain: `www.llkmusic.com`
- Apex redirect: `llkmusic.com` -> `https://www.llkmusic.com`
- Caddy / Let's Encrypt email: `kkadzi25@gmail.com`

For production, set at least these values in `.env` on the droplet:

```env
DEBUG=False
ALLOWED_HOSTS=www.llkmusic.com,llkmusic.com
CSRF_TRUSTED_ORIGINS=https://www.llkmusic.com,https://llkmusic.com
SITE_URL=https://www.llkmusic.com
DATABASE_URL=postgres://llkmusic:replace-db-password@db:5432/llkmusic
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_SSL_REDIRECT=True
SECURE_HSTS_SECONDS=31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS=True
POSTGRES_DB=llkmusic
POSTGRES_USER=llkmusic
POSTGRES_PASSWORD=replace-db-password
```

Contact form email delivery also requires SMTP settings. For Gmail, create an app password and use that instead of the normal Gmail account password:

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_TIMEOUT=10
EMAIL_HOST_USER=your-sender@gmail.com
EMAIL_HOST_PASSWORD=replace-with-app-password
DEFAULT_FROM_EMAIL=LLKMusic <your-sender@gmail.com>
CONTACT_FORM_RECIPIENTS=kkadzi25@gmail.com
```

## Stripe Checkout

The cart creates a hosted Stripe Checkout Session for the current available course prices. The server stores an order as pending payment and marks it paid only after Stripe's signed webhook confirms payment. Configure Stripe keys in `.env`; never put the secret or webhook signing key in browser code or commit them:

```env
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
SITE_URL=http://localhost:8000
```

Use Stripe test keys locally and live keys only in production. Add a Stripe webhook endpoint for `https://www.llkmusic.com/cart/stripe/webhook/` and subscribe to `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, and `checkout.session.expired`. Checkout uses the payment methods enabled in your Stripe Dashboard; include these events so delayed methods can finish or fail safely. Copy that endpoint's signing secret into `STRIPE_WEBHOOK_SECRET`. For local webhook testing, the Stripe CLI can forward events to `http://localhost:8000/cart/stripe/webhook/`; use the CLI's generated `whsec_...` value locally. The success page is for the customer experience; the signed webhook is what updates paid status and sends the order notification. See Stripe's [hosted Checkout guide](https://docs.stripe.com/checkout/quickstart?lang=python) and [webhook signature guide](https://docs.stripe.com/webhooks/signature?lang=python).

After deploying code that adds or changes database fields, apply migrations. The production container entrypoint runs migrations automatically; without Docker, run `python manage.py migrate`.

## Public form protection

Contact and checkout submissions use server-side protection without requiring a CAPTCHA service:

- A honeypot and signed form token reject filled spam traps, submissions without a valid token, and submissions made less than two seconds after loading a form. Tokens last 24 hours.
- Both endpoints share limits of five attempts per IP address (IPv6 /64) per ten-minute window and three valid submissions per email address per hour. HTTP 429 responses include `Retry-After`.
- Single-use tokens and ten-minute duplicate detection prevent repeated emails and orders. Failed contact email delivery releases the duplicate claim so the visitor can retry.
- Counters and claims live in the database, so protection works across Gunicorn workers and threads. Only keyed hashes are stored in the guard table; expired records are removed in bounded batches during submissions.
- Limits and time windows are defined by the `PUBLIC_FORM_*` settings in `llkmusic/settings.py`.

Apply migrations when deploying these changes. The existing container entrypoint does this automatically. Without Docker, run `python manage.py migrate`.

The production Compose service enables `TRUST_PROXY_IP` because Caddy overwrites `X-Real-IP` and the Django service is not exposed publicly. Keep this disabled when Django is directly reachable, and do not replace the trusted header with a visitor-supplied `X-Forwarded-For` value. If another CDN is placed in front of Caddy, configure its trusted proxy addresses before relying on forwarded client IPs.

Use a unique, private `SECRET_KEY` in production; the app refuses the example/development key when `DEBUG=False`. The key protects signed form tokens as well as Django sessions.

Django is upgraded to the [supported 5.2 LTS series](https://www.djangoproject.com/download/#supported-versions), and the SQL parser dependency includes the [latest security fixes](https://sqlparse.readthedocs.io/en/latest/changes.html). Static storage uses Django's current `STORAGES` configuration. Structured data is escaped before insertion into inline JSON-LD scripts.

### Email and further improvements

The site sends notifications only to `CONTACT_FORM_RECIPIENTS`, using your configured sender and the visitor's address as `Reply-To`. It does not send automated replies to arbitrary visitor addresses. These controls reduce abuse of website-generated mail; they do not filter unsolicited mail sent directly to your inbox.

For mail using an address at your own domain, verify SPF and DKIM with your email provider and configure DMARC through the domain's DNS provider. Those account/DNS settings are outside this repository and have not been verified or changed here. Google documents the setup in its [email sender guidelines](https://support.google.com/a/answer/81126).

If distributed spam continues, the next step is a server-verified challenge such as Turnstile plus edge request limits. Review real submissions before tightening limits, especially when visitors share an IP address. Good follow-up website work is to confirm course delivery and scheduling details, add previews with the owner's permission, and measure performance on real mobile devices.

## CI/CD

This repo includes a GitHub Actions workflow at `.github/workflows/deploy.yml` that runs Django checks and tests for pull requests targeting `main`. After a pull request is merged, the push to `main` runs the checks and tests again, then deploys if they pass.

- `main` is the production branch.
- Open pull requests against `main` to run the test job.
- Merge a passing pull request into `main` to trigger a production deploy.

Release flow:

```bash
git checkout -b feature/my-change
# make and commit the change
git push -u origin feature/my-change
# open a pull request targeting main and merge after checks pass
```

The workflow does two things:

- Runs Django CI checks against PostgreSQL.
- SSHes into the DigitalOcean droplet and runs `scripts/deploy-production.sh`.
- Performs an HTTPS smoke check against `https://www.llkmusic.com/` after deploy.

Required GitHub repository secrets:

```text
DO_HOST
DO_USER
DO_SSH_KEY
DO_SSH_PORT
DO_APP_DIR
```

Expected droplet setup:

- Repo cloned at the same path as `DO_APP_DIR`
- Recommended values: `DO_USER=kkadzielawa` and `DO_APP_DIR=/home/kkadzielawa/llkmusic`
- Production `.env` present on the droplet
- Docker and Docker Compose available
- `docker compose` plugin installed on the droplet
- `scripts/deploy-production.sh` executable

The deploy script intentionally refuses to continue if the droplet checkout has uncommitted changes. That keeps production deploys predictable and prevents server-side edits from being silently overwritten. After that clean-worktree check passes, it hard-resets the production checkout to `origin/main`, which lets production recover cleanly from forced branch realignments.
