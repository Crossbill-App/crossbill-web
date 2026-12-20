---
title: Analytics
description: Record which pages and features of the web app each user opens, in your instance's own database.
---

Analytics records which pages and features of the web app a user opens, and
when. Crossbill stores these analytics events in your instance's own database
and sends them nowhere else.

Analytics is off by default.

## Turning it on

Set `ANALYTICS_ENABLED=true` in `.env` and run `docker compose up -d`.

This records nothing by itself. Each user grants their own consent in
**Settings → Analytics** by switching on **Record analytics**.

## What is recorded

Each analytics event holds:

- **What you opened**: the page or feature. A page is stored as its route
  template, such as `/book/$bookId/flashcards`, with placeholders where the
  address has ids.
- **When**: the time Crossbill received the event.
- **Book and chapter**: the book and chapter the event is about, if any. If
  the book is deleted, the event stays and no longer names it.
- **Form factor**: _phone_, _tablet_ or _desktop_, from the width of the
  browser window.
- **Viewport size**: the width and height of the browser window.
- **User agent**: the browser's `User-Agent` header.

Analytics does not record:

- anything you wrote or read, such as the text of a note, a highlight or a
  search
- anything you do on your e-reader

## Removing events

- **A user withdraws consent**: switching off **Record analytics** asks for
  confirmation, then deletes all the events recorded for that user.
- **The instance switches it off**: setting `ANALYTICS_ENABLED=false` stops
  recording for everyone and deletes nothing. The **Analytics** section
  disappears from the settings, so users cannot delete their events until you
  turn analytics on again. Recording then resumes for the users who had
  granted consent.

## Reading the events

No page in Crossbill shows the events. Read them with SQL from the
`analytics_events` table. The `name` column holds the kind of event, and
`payload` holds its details as JSON, such as a page's route.

For example, to count which pages were opened in the last 30 days, open
`psql` in the database container:

```bash
docker compose exec postgres psql -U crossbill crossbill
```

and run:

```sql
SELECT payload->>'route' AS page, count(*) AS opened
FROM analytics_events
WHERE name = 'page_viewed'
  AND received_at > now() - interval '30 days'
GROUP BY page
ORDER BY opened DESC;
```
