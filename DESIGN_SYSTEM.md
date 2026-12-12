# Quanta design system

Authoritative tokens: design/tokens/quanta.json and quanta.css. Midnight #10121A, carbon #0B0D11, graphite #171A24, slate #222631, border #2D323E, stone #9198A8, silver #C9CDD6, porcelain #F3F4F7, solar #F4D451, hover #FFE477. Use dark text on solar buttons. Success/warning/error/info colors always pair with text or icon. No yellow everywhere, no glows on controls. Prefer 1px borders and restrained elevation. Body 14/22, small 12/18, captions 11/16 (avoid for critical copy), headings 18/24, 22/28, 28/36, 40/48; display 56/62, 76/82; responsive clamp on web. Space Grotesk display; Geist UI; Geist Mono technical. Grid 4px; spacing 4/8/12/16/24/32/48/64; radius 6/10/14/16; button 44px primary, 36px regular; native 28–32px controls. Desktop 1920x1080 review, 1280x720 minimum target, web responsive down to mobile; native editor desktop only. Sidebar 224px, hierarchy 240px, inspector 300px; resizable/collapsible. Keep viewport dominant; Game Director drawer rather than permanent fourth panel on smaller screens.

## Component contracts
| Component | Behavior and states |
|---|---|
| Button/icon button | primary solar, secondary outlined, ghost; hover/pressed/focus/disabled/loading; loading prevents duplicate submit; icon-only accessible label |
| Inputs | persistent label, hint, inline validation, keyboard, disabled reason; numeric min/max/unit; slider paired with editable value |
| Navigation | current route visible, breadcrumbs, keyboard focus; no duplicate global/sidebar menus unless distinct scope |
| Card | image with meaningful alt, title, type/status, explicit action; no nested competing click targets; image fallback |
| Search/filter | debounced query, clear, result count from real data, empty result reset |
| Dialog/drawer | focus trap, escape/cancel, restore focus, destructive confirmation names target, no accidental dismiss during commit |
| Status/progress | actual job stage, timestamp, cancel/retry if supported; indeterminate when duration unknown |
| Toast | brief noncritical confirmation; persistent actionable errors; screen-reader live region |
| Hierarchy | tree expand/collapse, select sync with viewport, search, stable ID; keyboard support |
| Inspector | grouped properties, units, validation, apply through command API, revert invalid input |
| Prompt composer | multiline, example prompts, capability limitations, submit, pending state, cancel; development provider badge |
| Blueprint | editable sections, dependency diagnostics, cost estimate (zero local provider), approve, revision conflict resolution |
| Rule builder | typed event/condition/action rows, validation, preview; advanced graph deferred |
| Asset tile | thumbnail/category/licence/size, inspect, place or reject with reason |

## Interaction and accessibility
Hover 150ms, press 100ms, panel 200ms, modal 220ms, workspace 280ms, optional brand 600–900ms; disable nonessential motion with reduced motion. Do not animate expensive layout repeatedly. Focus indicator 2px solar with offset, contrast target WCAG 2.2 AA web; test text contrast, keyboard-only flows, zoom 200%, screen reader labels and reduced motion. Native keyboard shortcuts visible, rebindable later; text controls suppress viewport shortcuts. Color is never sole signal. Empty/loading/error/offline/permission/unsupported states for every async surface. Preserve input on error. No decorative disabled placeholders masquerading as features. Responsive web: stack hero/actions below 768px; collapse navigation; use 1/2/3/4-column adaptive cards. Editor: collapse auxiliary panels below 1440px, allow full viewport and scroll inspector; no minimum width overflow at 1280px.

## Art direction and acceptance
Reference images in design/references are concept renders, not pixel-exact specification. Follow tokens and interaction requirements where images disagree (especially unsupported templates, fake metrics, glow, registered mark, changing taglines). Use actual runtime images after creation. Screenshots at 1920x1080 and 1280x720 plus web mobile; capture empty/error/loading and real populated states. No fake project progress, counters, credits or social data. Visual QA compares spacing, typography, contrast, density, consistent iconography and no clipping.
