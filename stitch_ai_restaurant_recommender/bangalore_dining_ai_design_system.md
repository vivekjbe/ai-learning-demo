---
name: "Bangalore Dining AI"
description: "Crisp editorial food-discovery light theme inspired by Zomato, designed for AI-powered Bangalore restaurant recommendations."
---

## Overview

Bangalore Dining AI is a crisp, editorial food-discovery interface built for high-clarity restaurant exploration and transparent AI-assisted decision-making. Inspired by Zomato's warm hospitality and modern SaaS precision, the system pairs airy off-white surfaces and hairline borders with warm coral-red calls to action and scannable semantic status cues. Every card and filter control prioritizes legibility, calm hierarchy, and zero visual clutter.

## Colors

The palette is strictly light-mode first: a cool off-white canvas (`#F8FAFC`) supports pure white cards (`#FFFFFF`) framed by 1px slate hairline borders (`#E2E8F0`). Warm Zomato coral-red (`#E23744`, hover `#C82333`, soft tint `#FFF1F2`) anchors primary actions and active selections, while semantic green, amber, and soft indigo-blue tints communicate ratings, constraint relaxations, and AI-generated summaries.

```yaml
colors:
  canvas: "#F8FAFC"
  surface: "#FFFFFF"
  surface-subtle: "#F1F5F9"
  border: "#E2E8F0"
  border-strong: "#CBD5E1"
  primary: "#C82333"
  on-primary: "#FFFFFF"
  coral: "#E23744"
  coral-hover: "#C82333"
  coral-tint: "#FFF1F2"
  text-primary: "#0F172A"
  text-secondary: "#475569"
  text-muted: "#94A3B8"
  rating-green: "#15803D"
  rating-green-accent: "#16A34A"
  rating-green-bg: "#DCFCE7"
  warning-amber: "#B45309"
  warning-amber-accent: "#D97706"
  warning-amber-bg: "#FEF3C7"
  ai-tint: "#EFF6FF"
  ai-border: "#BFDBFE"
  ai-accent: "#1D4ED8"
  error-red: "#B91C1C"
  error-red-bg: "#FEF2F2"
  error-red-border: "#FECACA"
```

## Typography

**Plus Jakarta Sans** provides geometric warmth and editorial authority for page titles, restaurant names, and section headers. **Inter** handles all filter controls, metadata chips, and AI explanation copy for crisp legibility at compact sizes, while **JetBrains Mono** supports rank badges and tabular numeric readouts.

```yaml
typography:
  display-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 36px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 22px
    fontWeight: 700
    lineHeight: 28px
    letterSpacing: -0.3px
  headline-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 18px
    fontWeight: 700
    lineHeight: 24px
    letterSpacing: -0.2px
  title-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: -0.1px
  title-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 21px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Inter"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 19px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  label-md:
    fontFamily: "Inter"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.1px
  mono-sm:
    fontFamily: "JetBrains Mono"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop viewports (`1280px+`) use a responsive 2-column application shell: a fixed `340px` left preference sidebar (`PreferenceSidebar`) paired with a fluid main results column (`max-w-4xl` content rhythm inside the fluid area), separated by a crisp 1px `#E2E8F0` hairline. On mobile (`< 1024px`), the sidebar collapses cleanly behind a top filter trigger / drawer so results remain immediately accessible. All spacing follows a 4px/8px grid.

```yaml
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 24px
  2xl: 32px
  sidebar: 340px
```

## Elevation & Depth

Depth is achieved primarily through surface contrast (`#FFFFFF` cards resting on `#F8FAFC` canvas) and crisp 1px `#E2E8F0` hairline borders rather than heavy drop shadows. Cards use a subtle `shadow-sm` (`0 1px 2px rgba(15, 23, 42, 0.04)`) that gently lifts on hover (`0 4px 12px rgba(15, 23, 42, 0.06)`). Never pair hairline borders with heavy or dark shadows.

## Shapes

Cards, banners, and sidebar panels use a consistent `12px` (`rounded-xl`) corner radius. Interactive buttons, inputs, and inset callout boxes use `8px` (`rounded-lg`), while status pills, cuisine tags, and rank badges use full pill rounding (`9999px`) or `6px` (`rounded-md`) for compact chips.

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 12px
  xl: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Interactions are crisp and immediate. Hover transitions on buttons, chips, and restaurant cards complete in `150ms` using `ease-out`, animating only color, border, and subtle elevation. Loading skeletons use a gentle opacity pulse rather than jarring movement.

```yaml
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

- **Tone:** Helpful, concise, and locally grounded in Bangalore's neighborhoods (Koramangala, Indiranagar, Jayanagar, Whitefield, Church Street).
- **Capitalisation:** Sentence case for headings, labels, and banner explanations; title case for restaurant names and cuisine tags.
- **Numbers:** Tabular numerals (`tabular-nums`) for ratings, vote counts, and INR currency (`₹950 for two`).
- **States:** Empty and error states clearly explain what happened and offer a single direct recovery action ("Reset Filters" or "Retry Request").

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Banner** → `@components/banner.html` — `banner-info`, `banner-with-action`, `banner-dismissible`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
