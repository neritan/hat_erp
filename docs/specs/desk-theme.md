# Desk theme: the Hatix website's look inside the app

Status: building on `hatix_desk_theme` · Follows [website.md](website.md)

## Goal

The desk (`/desk`) and the login page look like the Hatix website, so going from the website into the app feels like one product. It applies to every user. The theme changes the look only: layout, pages and permissions stay the same.

## What changes

| | Frappe today | Hatix |
|---|---|---|
| Font | Inter | Geist, the website's font (already served by Hatix) |
| Greys | neutral (#171717 … #f8f8f8) | slate, as on the website (#0f172a … #f8fafc) |
| Primary buttons | black | indigo → purple gradient, like the website's buttons |
| Links and focus | blue | indigo |
| Cards and widgets | 8 px corners, flat | 12 px corners, light border, soft shadow on hover |
| Accent | none | the website's thin blue → purple → pink line along the top of the screen |
| Login page | Frappe's | slate background, Geist, gradient button, the Hatix logo |

- **Light mode only.** Dark mode keeps Frappe's colours, with the Geist font.

## Settings (HAT Settings → Theme)

System Managers and HAT Staff can change the theme without a deploy. Users see the change when they next load or reload a page.

| Setting | Default | Effect |
|---|---|---|
| Use the Hatix theme | on | Off: the desk and the login page look as Frappe's do (the theme's stylesheets aren't loaded) |
| Greys | Slate | Slate (the website's) or Neutral (Frappe's) |
| Show the rainbow line | on | The line along the top of the screen |
| Button gradient: start / end | #4f46e5 / #9333ea | The primary buttons; the same colour twice gives a plain button |
| Links and focus | #4f46e5 | Links in text, and the outline of the field or button in focus |

Only colours like `#4f46e5` are accepted; anything else falls back to the default. The font, corners and layout stay in code.
- Text keeps enough contrast to stay readable (WCAG AA).
- Works on Frappe 16 (dev server) and Frappe 17: the theme overrides the CSS variables both versions share, plus a few classes.

## Acceptance criteria

1. As any user, the desk uses Geist, slate greys and gradient primary buttons; the rainbow line shows at the top.
2. The login page matches the website's look.
3. Switching to dark mode still works and stays readable.
4. Nothing moves: sidebars, lists, forms and dialogs keep their layout.
5. The public website is unchanged.
6. Changing a colour, the greys or the rainbow line in HAT Settings shows in the desk and on the login page after a reload; turning the theme off brings back Frappe's look, and on again restores it.
