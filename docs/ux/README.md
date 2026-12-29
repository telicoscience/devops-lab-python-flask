# PulseOps interface

| Surface | Main decision | Keyboard path |
| --- | --- | --- |
| Home | Choose a simulation or check published evidence | Skip to main, then replay |
| Status | Is the observation recent? | Read counts, expand the table |
| Demo | What caused the incident? | Play or step, pause and reset |
| Sign in | Establish a team session | Password, submit |
| Console | Manage an approved service | Create, review, edit and confirm |

The previous landing page used plain links. The other four screens carried separate styles and navigation. See the [screenshots](shots/) by view and width. Shared Jinja base and theme use native headings, system fonts, fluid spacing, teal actions on white, navy navigation, high contrast focus rings and amber warnings with text. Charts use stripes for failures and equivalent tables. The theme is rendered into the existing style tag to respect the current CSP. No external fonts or assets are required. Keep simulation and live data on separate routes.
