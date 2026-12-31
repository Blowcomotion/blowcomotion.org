# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Check / fix import sorting (runs automatically on commit via pre-commit hook)
isort --check-only blowcomotion/ --diff
isort blowcomotion/

# Collect static (production deploys only — not needed in local dev; production uses ManifestStaticFilesStorage)
python manage.py collectstatic --noinput
```

## Static files — source vs. collected

**Always edit files under `[app_name]/static/`**, never under `static/` (the collected root). Django's `collectstatic` copies from `blowcomotion/static/` → `static/`; changes to `static/` are invisible to git and get overwritten on next deploy.

## Settings split

`blowcomotion/settings/` has four files:
- `base.py` — shared settings
- `dev.py` — `DEBUG=True`, console email, reCAPTCHA keys commented out
- `production.py` — `DEBUG=False`, secure cookies
- `local.py` — secrets not in repo (API keys, reCAPTCHA keys, `SECRET_KEY`); imported by both dev and production

## Architecture overview

**Django + Wagtail CMS.** Wagtail handles all CMS pages via a single catch-all URL at the bottom of `urls.py`. Everything above it is a named Django view.

**Hybrid app layout:** domain apps (`gigs`, `attendance`, `charts`, `instruments`, `members`) hold views, forms, urls, templates, tests, and management commands for their domain. ALL models for these five apps live in the `blowcomotion` app, in the `blowcomotion/models/` package — this is legacy from the #312 split, done to avoid migration/content-type risk on existing production data. These five apps must not gain a `models.py` or `migrations/` of their own. **New apps for new domains are not bound by this** — they may define their own `models.py` and migrations with their own tables, since there's no existing production data to migrate around. `blowcomotion/` itself also keeps StreamField blocks (`blowcomotion/blocks/`), the Wagtail admin wiring (`snippet_viewsets.py`, `chooser_viewsets.py`, `wagtail_hooks.py`), and cross-domain/infra management commands.

**Public form pipeline:** All public-facing form submissions (contact, join band, booking, donate, feedback, member signup) POST to a single `/process-form/` endpoint handled by `process_form()` in `views.py`. The form type is identified by a hidden `form_type` field.

**Attendance and birthdays** are protected by role-based access: `@login_required` plus `@permission_required('blowcomotion.add_attendancerecord', ...)` or `@permission_required('blowcomotion.view_attendancerecord', ...)` (granted via the Attendance Taker role). This replaced the old shared HTTP Basic Auth password scheme.

**Form triage (Claude API):** After a public form (contact, join, booking, donate, feedback) is saved, `blowcomotion/triage.py` asks Claude Haiku on a background thread to flag likely spam, summarize the request, extract booking details (date, venue, budget, event type), list `CachedGig` rows on the requested date, and draft a reply grounded in the live text of the FAQ page plus the form's own page (`CONTEXT_PAGES` in `triage.py`, looked up by slug, public pages only). The result is appended to the admin notification email (subject prefixed `[Likely spam]` when flagged); the submitter now gets a separate copy without it. Requires `ANTHROPIC_API_KEY` in `local.py`; absent → the admin email sends without triage. On timeout, bad key, or refusal the admin email still sends, with a one-line "triage unavailable" note.
## reCAPTCHA — required on every public form

**Every form that accepts public POST submissions must:**
1. Be validated server-side by `_validate_recaptcha(request)` (in `blowcomotion/views.py`) before processing
2. Show the disclosure notice "This site is protected by reCAPTCHA." below the submit button

The disclosure notice is injected automatically by `form.js` for any form matching:
- `form[hx-post*="process-form"]` or `form[action*="process-form"]` — public CMS forms
- `form#member-form` — member portal forms
- `form[data-recaptcha]` — any other form type; add this attribute to opt in

The reCAPTCHA script and `form.js` load when `include_form_js=True` is in the template context (set by the view). In dev with no keys configured, `_validate_recaptcha` skips validation; in production it rejects submissions without a valid token.

**When adding a new public form:**
- Pass `include_form_js=True` in the view context (GET and POST)
- Call `_validate_recaptcha(request)` at the top of the POST handler before any processing
- Use `id="member-form"` on member portal forms, or route through `/process-form/` for CMS block forms — the notice appears automatically
- For any other form type, add `data-recaptcha` to the `<form>` element — `form.js` picks it up automatically

**Do NOT add inline reCAPTCHA submit handlers to templates.** `form.js` already attaches a submit handler to every `form#member-form` and `form[action*="process-form"]`. Adding a second `addEventListener('submit', ...)` in a template's `{% block extra_js %}` causes two concurrent handlers to both call `grecaptcha.execute()` and `form.submit()`, resulting in the form being submitted twice — two server requests, two emails sent, two tokens created.

## Commits and PRs

- GPG-sign all commits (`git commit -S`)
- No emojis in commit messages or PR descriptions
- No `Co-Authored-By` lines
- Conventional commit prefixes: `feat:`, `fix:`, `refactor:`, `chore:`
- PR base branch: `development` (not `main`)
