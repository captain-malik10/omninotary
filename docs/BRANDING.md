# Branding

The UI uses the official OmniTeckno / OmniOS identity. Nothing was invented: logos were downloaded from the official
sites and colours were taken from their published CSS. Colours were cross-checked by sampling the logo pixels with Pillow.

## Sources (fetched 2026-12-05)
| Asset | Source URL | File in repo |
|-------|-----------|--------------|
| OmniTeckno logo (for dark backgrounds, white wordmark + blue) | https://www.omniteckno.com/static/images/logo_dark.png | `frontend/src/assets/brand/omniteckno-logo-dark.png` (transparent margin trimmed to the artwork: 430×162, proportions unchanged) |
| OmniTeckno mark / site icon | https://www.omniteckno.com/static/img/Frame%2038.png | `frontend/src/assets/brand/omniteckno-mark.png` (resized 256×256), `frontend/public/favicon.png` (64×64) |
| OmniOS app icon | https://www.omnios.us/apple-icon | `frontend/src/assets/brand/omnios-icon.png` (180×180) |
| Colour tokens | https://www.omniteckno.com/static/css/main.css (`:root` custom properties) | `frontend/src/theme.css` (`@theme`) |

## Colour tokens
| Token (theme.css) | Hex | Origin |
|-------------------|-----|--------|
| `brand` | `#00AEFF` | Dominant logo blue (Pillow sample of logo_dark.png, Frame 38.png and the OmniOS icon) |
| `brand-bright` | `#00BFFF` | `--color-primary` (omniteckno.com) |
| `brand-light` | `#38BDF8` | `--color-primary-light` / `--color-info` |
| `brand-dark` | `#0047B8` | `--color-primary-dark` |
| `navy` | `#060B14` | `--color-primary-navy` (also the OmniOS icon background) |
| `navy-800` | `#0B1322` | `--color-bg-card` |
| `navy-700` | `#0E1A30` | `--color-bg-card-hover` |
| `navy-line` | `#1A2844` | `--color-border` |
| `slate-text` | `#94A3B8` | `--color-text-secondary` |
| `success` | `#10B981` | `--color-success` |
| `warning` | `#F59E0B` | `--color-warning` |
| `danger` | `#EF4444` | `--color-error` |

The application uses the navy palette for the sidebar and login screen (the logo is designed for dark backgrounds). Content
areas are light for legibility, with brand blue for primary actions.

## Typography
`--font-heading: Poppins` and `--font-primary: Inter` (omniteckno.com main.css). They are self-hosted through
`@fontsource/poppins` and `@fontsource/inter`, so there are no Google Fonts or CDN requests (Nginx CSP: `font-src 'self'`).
