# Site assets

Files the public CV page may load from its own origin, by relative URL
(`assets/...`). The page works in full without them: a missing script leaves
native disclosure, a missing font leaves the system fallback.

The publish workflow copies `deploy/site/static/` into the site's `public/`
directory. Paths carry the version, so a file never changes under its name and
the site serves `assets/**` as immutable. To update a library or a font, add
the new versioned directory, point the page at it, and remove the old one: see
`README_DEV.md`, "Site Assets".

Every file below was taken from the npm registry at the exact version, from a
tarball whose SHA-512 matched the registry's `dist.integrity`. No package was
installed and no package script ran. Licences were read on each project's own
site or repository on 2026-12-26.

## Libraries

| File | Package and version | Bytes | Licence |
|---|---|---|---|
| `vendor/gsap-3.15.1/gsap.min.js` | `gsap` 3.15.1, `dist/gsap.min.js` | 73357 | GSAP Standard "no charge" licence |
| `vendor/gsap-3.15.1/Flip.min.js` | `gsap` 3.15.1, `dist/Flip.min.js` | 25596 | same |
| `vendor/gsap-3.15.1/DrawSVGPlugin.min.js` | `gsap` 3.15.1, `dist/DrawSVGPlugin.min.js` | 4351 | same |
| `vendor/gsap-3.15.1/SplitText.min.js` | `gsap` 3.15.1, `dist/SplitText.min.js` | 7955 | same |
| `vendor/roughjs-4.6.6/rough.js` | `roughjs` 4.6.6, `bundled/rough.js` | 27762 | MIT, © 2019 Preet Shihn |

- GSAP is not open source. Its licence (<https://gsap.com/standard-license>,
  copied in `vendor/gsap-3.15.1/LICENSE.md`) grants use, reproduction and
  display on any website at no charge, forbids use in a visual animation
  builder that competes with Webflow, and forbids removing the notices in the
  files. The npm package ships no licence file; the copy here was written from
  the licence page.
- Rough.js: `vendor/roughjs-4.6.6/LICENSE` is the package's own file and
  matches <https://github.com/rough-stuff/rough/blob/master/LICENSE>.

Registry integrity of the two tarballs:

- `gsap-3.15.1.tgz`: `sha512-63yjWRFWj3QRP1UOuD8kcidCcy3nxb1mMRpwHr/xJRvPfm9GtWOXFAYUiL0ro1fgPq2nY53LR+98pAgy9BumBg==`
- `roughjs-4.6.6.tgz`: `sha512-ZUz/69+SYpFN/g/lUlo2FXcIjRkSu3nDarreVdGGndHEBJ6cXPdKguS8JGxwj5HA5xIbVKSmLgr5b3AWxtRfvQ==`

## Fonts

All WOFF2, Latin subset, SIL Open Font License 1.1. Each directory holds the
licence file its package ships.

| File | Package and version | Bytes | Copyright |
|---|---|---|---|
| `fonts/inter-5.3.2/inter-latin-wght-normal.woff2` | `@fontsource-variable/inter` 5.3.2 | 48368 | © 2016 The Inter Project Authors |
| `fonts/ibm-plex-mono-2.5.0/IBMPlexMono-Regular-Latin1.woff2` | `@ibm/plex-mono` 2.5.0 | 17544 | © 2017 IBM Corp., Reserved Font Name "Plex" |
| `fonts/ibm-plex-mono-2.5.0/IBMPlexMono-Medium-Latin1.woff2` | `@ibm/plex-mono` 2.5.0 | 17868 | same |
| `fonts/caveat-5.3.1/caveat-latin-600-normal.woff2` | `@fontsource/caveat` 5.3.1 | 51220 | © 2014 The Caveat Project Authors |
| `fonts/caveat-5.3.1/caveat-latin-700-normal.woff2` | `@fontsource/caveat` 5.3.1 | 51020 | same |
| `fonts/jost-5.3.1/jost-latin-wght-normal.woff2` | `@fontsource-variable/jost` 5.3.1 | 26576 | © 2020 The Jost Project Authors |

- Inter and Jost are variable fonts with one weight axis (100 to 900).
- IBM Plex Mono comes from IBM's own package, whose Latin subset IBM built and
  named: the licence reserves the name "Plex" for unmodified versions.
- The Fontsource packages are one release behind the newest: 6.0.0 of each
  was published on 2026-12-25, the day before these files were taken.

Registry integrity of the four tarballs:

- `@fontsource-variable/inter` 5.3.2, `@fontsource/caveat` 5.3.1,
  `@fontsource-variable/jost` 5.3.1 and `@ibm/plex-mono` 2.5.0 were each
  checked against `dist.integrity` when downloaded; `@ibm/plex-mono` 2.5.0 is
  `sha512-STBJIPxPomOYPmBMO7z5TKPJUotAF9u3gAUumTqVgwgrAO+K4FRNh0MlhsoJjKhJKsMbBJR10/bk4inkj/wc1w==`.

## Unicode ranges

For the `@font-face` rules of a theme:

- Fontsource Latin subset (Inter, Caveat, Jost): `U+0000-00FF, U+0131,
  U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329,
  U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD`
- IBM Plex Mono Latin1: `U+0020-007E, U+00A0-00FF, U+0131, U+0152-0153,
  U+02C6, U+02DA, U+02DC, U+2013-2014, U+2018-201A, U+201C-201E, U+2020-2022,
  U+2026, U+2030, U+2039-203A, U+2044, U+20AC, U+2122, U+2212, U+FB01-FB02`
