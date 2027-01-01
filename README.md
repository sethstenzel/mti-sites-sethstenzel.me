# sethstenzel.me

Portfolio and blog, built with [Django](https://www.djangoproject.com/) and [Wagtail](https://wagtail.org/).

## Run it locally

Needs [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env
uv run python manage.py migrate
uv run python manage.py import_content    # starting pages, projects and résumés
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

The site is at <http://localhost:8000> and the admin at <http://localhost:8000/admin/>.

Tests: `uv run python manage.py test mti_sites_sethstenzel_me --parallel`

## Write a blog post

1. Sign in at <https://sethstenzel.me/admin/>.
2. Pages > Home > Blog > Add child page.
3. Fill in the title and body, then Publish, or Save draft to finish later.

The body is made of blocks: markdown, rich text, image, code, quote and embed (YouTube links).
Series and tags are optional. Posts in the same series link to each other in order of their part number.

Projects are edited on the Portfolio page, and contact form messages are under Messages.

## Edit a résumé

Pages > Home > Résumés. Contact details are on the Résumés page itself; each role is a page below it.
The PDF is a separate file: after publishing a change, print the page to PDF from a browser (the print
layout hides the site's header and footer) and replace the file in the page's PDF field.

## Where things live

| Path | What |
| --- | --- |
| `src/mti_sites_sethstenzel_me/website/` | Models, templates, styles, tests |
| `src/web_hook_listener/` | Receives GitHub pushes and runs `deploy.sh update` |
| `deploy/` | systemd, nginx, gunicorn and logrotate config |
| `var/` | Database, uploads, backups, Gmail token. **Not in git.** |

## Deploy

Content changes go live from the admin. For code changes, push to `main`, then:

```bash
gh workflow run ci.yml
```

That runs the tests, moves `release` up to `main`, and GitHub's webhook tells the server to deploy.
Pushing to `release` directly also deploys, but skips the tests.

On the server, `deploy.sh update` backs up the database, installs, migrates, reloads gunicorn and checks
the site's health. If anything fails it goes back to the previous commit. After changing anything in
`deploy/` other than `gunicorn.conf.py`, run `deploy/server-setup.sh` as root.

The newest 14 backups are in `var/backups/` on the server, made on each deploy and every night.

## Contact form email

Messages are always saved in the admin. They are also emailed through the Gmail API when
`CONTACT_RECIPIENT_EMAIL` is set and `var/gmail/token.json` is valid. To renew the token, put the OAuth
client file at `var/gmail/credentials.json` on a desktop machine, run
`uv run python manage.py gmail_authorize`, and copy the new `token.json` to the server.
