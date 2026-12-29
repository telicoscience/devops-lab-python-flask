# PulseOps interface

| Surface | Main decision | Keyboard path |
| --- | --- | --- |
| Home | Choose a simulation or check published evidence | Skip to main, then replay |
| Status | Is the observation recent? | Read counts, expand the table |
| Demo | What caused the incident? | Play or step, pause and reset |
| Sign in | Establish a team session | Password, submit |
| Console | Manage an approved service | Create, review, edit and confirm |

The previous landing page used plain links. The other four screens carried separate styles and navigation. See the [screenshots](shots/) by view and width. Shared Jinja base and theme use native headings, system fonts, fluid spacing, teal actions on white, navy navigation, high contrast focus rings and amber warnings with text. Charts use stripes for failures and equivalent tables. The theme is rendered into the existing style tag to respect the current CSP. No external fonts or assets are required. Keep simulation and live data on separate routes.

## Chromium screenshots

Each pair uses the same local fixture. The console uses a temporary session. The empty snapshot illustrates a fresh installation. See the [populated reference snapshot](shots/reference.jpg) for a dependency incident.

| View | Original mobile | Original desktop | New mobile | New desktop |
| --- | --- | --- | --- | --- |
| home | [before 360](shots/before-home-360.jpg) | [before 1366](shots/before-home-1366.jpg) | [after 360](shots/after-home-360.jpg) | [after 1366](shots/after-home-1366.jpg) |
| demo | [before 360](shots/before-demo-360.jpg) | [before 1366](shots/before-demo-1366.jpg) | [after 360](shots/after-demo-360.jpg) | [after 1366](shots/after-demo-1366.jpg) |
| status | [before 360](shots/before-status-360.jpg) | [before 1366](shots/before-status-1366.jpg) | [after 360](shots/after-status-360.jpg) | [after 1366](shots/after-status-1366.jpg) |
| login | [before 360](shots/before-login-360.jpg) | [before 1366](shots/before-login-1366.jpg) | [after 360](shots/after-login-360.jpg) | [after 1366](shots/after-login-1366.jpg) |
| admin | [before 360](shots/before-admin-360.jpg) | [before 1366](shots/before-admin-1366.jpg) | [after 360](shots/after-admin-360.jpg) | [after 1366](shots/after-admin-1366.jpg) |

## Reproduce the interaction checks

In a disposable Python 3.12 environment with the development requirements, install Playwright separately. The test binds only an ephemeral loopback port and uses an in-memory database and a generated operator password.

    python -m pip install playwright
    python -m playwright install chromium
    PYTHONPATH=. python docs/ux/browser.py

Set CHROMIUM_PATH for an existing compatible browser. Each viewport gets a fresh database. Expect four PASS lines. The 2× case uses CSS zoom. Primary contrast ratios calculated from the theme's sRGB colors are 12.75:1 for navigation, 7.08:1 for action text, 6.39:1 for secondary text on the page, 7.45:1 for warning text on white and 5.50:1 for the focus outline against white. Use the [state matrix](states.md) when reviewing labels and chart alternatives.
