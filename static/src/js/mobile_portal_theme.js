// Hik Gym Mobile Portal: appearance and accessible colours (19.0.1.2.0).
//
// Three appearances (website setting hik_mp_appearance, values unchanged):
// - "light" (class hik-mp-theme-light), "dark" (class hik-mp-theme-dark): fixed palettes from the
//   stylesheet. This script only adds the accent colours.
// - "native" (class hik-mp-theme-native, set from hik_mp_appearance = auto, labelled "Selon le thème
//   du site"): the page, surfaces, texts and borders are derived from the native background of the
//   website theme, read on <main> (or <body>) before any module colour is applied to the page.
//
// The accent (--o-color-1, then --primary, read in the browser) is adjusted for every appearance:
// - the button text is white or near-black, whichever gives more contrast;
// - the button background is moved until that text reaches 4.5:1; hover and active move the same way;
// - the accent used as text and icons is moved until it reaches 4.5:1 on every surface of the palette.
// Every value written to the page is checked as a valid, opaque rgb() colour; otherwise nothing is
// written and the stylesheet fallbacks stay in use. Nothing is written on the theme itself.
//
// Without JavaScript: the light palette and the module's fallback accent (mobile_portal.scss).
// The colour functions are pure: tests/js/contrast_check.js checks them without a browser.

(function (global) {
    "use strict";

    var MIN_RATIO = 4.5;
    var WHITE = [255, 255, 255];
    var INK = [17, 17, 17];
    var BLACK = [0, 0, 0];
    var DARK_LUMINANCE_LIMIT = 0.18;
    // Every token the native appearance derives. All of them are written, or none: a partly derived
    // palette would mix two appearances (light badges on a dark page, for example).
    var TOKENS = ["--hik-mp-page", "--hik-mp-surface", "--hik-mp-nav", "--hik-mp-text",
                  "--hik-mp-muted", "--hik-mp-border", "--hik-mp-hover", "--hik-mp-muted-bg",
                  "--hik-mp-muted-text", "--hik-mp-danger", "--hik-mp-chev", "--hik-mp-focus",
                  "--hik-mp-ok-bg", "--hik-mp-ok-text", "--hik-mp-warn-bg", "--hik-mp-warn-text",
                  "--hik-mp-accent-edge"];

    // Accent used when the theme colour cannot be read (transparent, invalid, unknown variable). It is
    // still adjusted for contrast on the palette surfaces, exactly like a theme colour: #0b5ed7.
    var FALLBACK_ACCENT = [11, 94, 215];

    // Candidate colours of the native appearance, taken from the two fixed palettes of
    // mobile_portal.scss (same values; tests/js/contrast_check.js checks each pair).
    var DANGER = { light: "#a72733", dark: "#ff8a8a" };
    var BADGE = {
        light: { ok: ["#d1e7dd", "#0f5132"], warn: ["#fff3cd", "#573f00"] },
        dark: { ok: ["#0f3d28", "#9be3bd"], warn: ["#3d3000", "#ffd966"] },
    };

    // "rgb(r, g, b)" or "rgba(r, g, b, a)" -> [r, g, b, a], or null.
    function parseColor(value) {
        var match = /rgba?\(([^)]+)\)/.exec(value || "");
        if (!match) {
            return null;
        }
        var parts = match[1].split(/[\s,\/]+/).filter(Boolean);
        if (parts.length < 3) {
            return null;
        }
        var alpha = 1;
        if (parts[3] !== undefined) {
            alpha = parts[3].slice(-1) === "%" ? parseFloat(parts[3]) / 100 : parseFloat(parts[3]);
        }
        return [parseFloat(parts[0]), parseFloat(parts[1]), parseFloat(parts[2]), alpha];
    }

    // A value may be written only if it is an opaque colour with three finite channels in 0..255.
    function isUsable(rgba) {
        return !!rgba && rgba.length >= 4 && rgba.slice(0, 3).every(function (c) {
            return isFinite(c) && c >= 0 && c <= 255;
        }) && isFinite(rgba[3]) && rgba[3] >= 0.99;
    }

    function toCss(rgb) {
        return "rgb(" + rgb.map(function (c) { return Math.round(c); }).join(", ") + ")";
    }

    // Relative luminance (WCAG 2.2), 0 = black, 1 = white.
    function luminance(rgb) {
        var channels = rgb.slice(0, 3).map(function (c) {
            var s = c / 255;
            return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
        });
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
    }

    function contrast(a, b) {
        var la = luminance(a);
        var lb = luminance(b);
        return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
    }

    // Linear mix of a colour towards a target (0 = unchanged, 1 = target), rounded to whole channels
    // as the CSS output is: the contrast is checked on the value that the browser will really use.
    function mix(colour, target, t) {
        return colour.slice(0, 3).map(function (c, i) { return Math.round(c + (target[i] - c) * t); });
    }

    function passesAll(colour, backgrounds) {
        return backgrounds.every(function (bg) { return contrast(colour, bg) >= MIN_RATIO; });
    }

    // Smallest step towards the target that reaches the minimum contrast on every background.
    function adjust(colour, target, backgrounds) {
        for (var step = 0; step <= 100; step += 1) {
            var candidate = mix(colour, target, step / 100);
            if (passesAll(candidate, backgrounds)) {
                return candidate;
            }
        }
        return target;
    }

    // Button colours for an accent: text, default, hover and active backgrounds.
    function pickButton(accent) {
        var textIsWhite = contrast(accent, WHITE) >= contrast(accent, INK);
        var text = textIsWhite ? WHITE : INK;
        var target = textIsWhite ? BLACK : WHITE;
        var base = adjust(accent, target, [text]);
        return {
            text: toCss(text),
            background: toCss(base),
            hover: toCss(mix(base, target, 0.08)),
            active: toCss(mix(base, target, 0.16)),
        };
    }

    // Accent used as text and icons, on every background given (page, surfaces, navigation bars).
    // It is moved towards black first, then towards white if black cannot reach 4.5:1.
    function pickLink(accent, backgrounds) {
        var towardsBlack = adjust(accent, BLACK, backgrounds);
        if (passesAll(towardsBlack, backgrounds)) {
            return toCss(towardsBlack);
        }
        return toCss(adjust(accent, WHITE, backgrounds));
    }

    // Derived palette of the native appearance. "native" is the background of the website content,
    // "nativeText" its text colour. Surfaces move slightly away from the background, towards the
    // opposite side of the luminance, so cards and bars stay distinct. Texts keep the native colour
    // when it is readable, otherwise they fall back to black or white. Every text is checked on every
    // background where it can appear: page, cards, navigation bars and the track of segmented controls.
    function deriveNative(native, nativeText) {
        // Surfaces move from the native background towards white or black: first in the natural
        // direction (lighter on dark backgrounds, darker on light ones), then the other one, which is
        // needed on mid-tone backgrounds where neither text colour would survive the natural move.
        // The first move, at the smallest distance, that leaves one text colour readable everywhere wins.
        var natural = luminance(native) < DARK_LUMINANCE_LIMIT ? WHITE : BLACK;
        var opposite = natural === WHITE ? BLACK : WHITE;
        var found = null;
        [natural, opposite].some(function (direction) {
            for (var k = 7; k <= 50; k += 1) {
                var surface = mix(native, direction, k / 100);
                var nav = mix(native, direction, k / 200);
                var track = mix(surface, direction, 0.06);
                var backgrounds = [native, surface, nav, track];
                var text = [nativeText, BLACK, WHITE].filter(function (candidate) {
                    return passesAll(candidate, backgrounds);
                })[0];
                if (text) {
                    found = { surface: surface, nav: nav, track: track, text: text, backgrounds: backgrounds };
                    return true;
                }
            }
            return false;
        });
        if (!found) {
            // Unreachable for a plain background (black or white always reach 4.5:1 on the page itself):
            // the page keeps its colour, its own readable text, and the surfaces stay the page colour.
            var fallback = [nativeText, BLACK, WHITE].filter(function (candidate) {
                return passesAll(candidate, [native]);
            })[0] || (contrast(BLACK, native) >= contrast(WHITE, native) ? BLACK : WHITE);
            found = { surface: native, nav: native, track: native, text: fallback, backgrounds: [native] };
        }
        var surface = found.surface;
        var nav = found.nav;
        var track = found.track;
        var text = found.text;
        var backgrounds = found.backgrounds;
        // Secondary text: the least contrasted mix that still reaches 4.5:1 everywhere, starting at 30%
        // towards the surface, so it is visibly secondary; the main text when no mix qualifies.
        var muted = text;
        for (var t = 30; t <= 100; t += 1) {
            var candidate = mix(text, surface, t / 100);
            if (passesAll(candidate, backgrounds)) {
                muted = candidate;
                break;
            }
        }
        // Dark surfaces take the dark candidates of the fixed palettes, light surfaces the light ones.
        // The first candidate that passes on every background is kept.
        var darkSurface = luminance(surface) < DARK_LUMINANCE_LIMIT;
        var danger = pickFrom(darkSurface ? [DANGER.dark, DANGER.light] : [DANGER.light, DANGER.dark],
                              backgrounds, text);
        var badges = darkSurface ? BADGE.dark : BADGE.light;
        return {
            page: native,
            surface: surface,
            nav: nav,
            text: text,
            muted: muted,
            border: mix(surface, text, 0.22),
            hover: mix(surface, text, 0.06),
            mutedBg: track,
            mutedText: text,
            danger: danger,
            // Chevrons and icons: the main text colour, so they stay as readable as the labels they follow.
            chev: text,
            focus: text,
            okBg: hexRgb(badges.ok[0]),
            okText: hexRgb(badges.ok[1]),
            warnBg: hexRgb(badges.warn[0]),
            warnText: hexRgb(badges.warn[1]),
        };
    }

    // Non-text graphics (WCAG 1.4.11): 3:1 on every background where they are drawn.
    function visibleOn(rgb, backgrounds) {
        return backgrounds.every(function (bg) { return contrast(rgb, bg) >= 3; });
    }

    // "#rrggbb" -> [r, g, b]
    function hexRgb(hex) {
        return [0, 2, 4].map(function (i) { return parseInt(hex.slice(1 + i, 3 + i), 16); });
    }

    // First colour of the list that reaches 4.5:1 on every background; otherwise the fallback colour.
    function pickFrom(candidates, backgrounds, fallback) {
        var found = candidates.map(hexRgb).filter(function (rgb) {
            return passesAll(rgb, backgrounds);
        })[0];
        return found || fallback;
    }

    // Resolves a CSS colour expression as the browser does, on the app layer. A sentinel is set first:
    // if the browser rejects the expression (invalid colour, unknown variable), the sentinel stays and
    // null is returned. Transparent or partly transparent results are rejected as well.
    function resolveColour(root, expression) {
        var probe = global.document.createElement("span");
        var sentinel = "rgb(1, 2, 3)";
        probe.style.display = "none";
        probe.style.color = sentinel;
        root.appendChild(probe);
        probe.style.color = expression;
        var computed = global.getComputedStyle(probe).color;
        root.removeChild(probe);
        if (computed === sentinel) {
            return null;
        }
        var rgba = parseColor(computed);
        return isUsable(rgba) ? rgba.slice(0, 3) : null;
    }

    function readAccent(root) {
        return resolveColour(root, "var(--o-color-1, var(--primary, #0b5ed7))");
    }

    // Native background: the first opaque background going up from <main>, skipping the module's own
    // wrapper (it paints the app pages). Falls back to white when the theme sets none.
    function nativeElement(root) {
        return global.document.querySelector("main") || root;
    }

    function nativeBackground(root) {
        for (var el = nativeElement(root); el && el.nodeType === 1; el = el.parentElement) {
            if (el.classList.contains("hik-mp-on") || el.classList.contains("hik-mp-app")) {
                continue;
            }
            var rgba = parseColor(global.getComputedStyle(el).backgroundColor);
            if (isUsable(rgba)) {
                return rgba.slice(0, 3);
            }
        }
        return WHITE;
    }

    function nativeText(root) {
        var rgba = parseColor(global.getComputedStyle(nativeElement(root)).color);
        return rgba && isUsable(rgba) ? rgba.slice(0, 3) : INK;
    }

    // Palette tokens of a fixed appearance, as the stylesheet defines them (read, not copied).
    function fixedSurfaces(root) {
        return ["var(--hik-mp-page)", "var(--hik-mp-surface)", "var(--hik-mp-nav)"].map(function (expression) {
            return resolveColour(root, expression);
        }).filter(function (rgb) { return rgb !== null; });
    }

    function apply(root) {
        var mode;
        if (root.classList.contains("hik-mp-theme-auto")) {
            mode = "native";
            root.classList.remove("hik-mp-theme-auto");
            root.classList.add("hik-mp-theme-native");
        } else if (root.classList.contains("hik-mp-theme-dark")) {
            mode = "dark";
        } else {
            mode = "light";
        }
        var values = {};
        var surfaces;
        if (mode === "native") {
            var derived = deriveNative(nativeBackground(root), nativeText(root));
            values["--hik-mp-page"] = derived.page;
            values["--hik-mp-surface"] = derived.surface;
            values["--hik-mp-nav"] = derived.nav;
            values["--hik-mp-text"] = derived.text;
            values["--hik-mp-muted"] = derived.muted;
            values["--hik-mp-border"] = derived.border;
            values["--hik-mp-hover"] = derived.hover;
            values["--hik-mp-muted-bg"] = derived.mutedBg;
            values["--hik-mp-muted-text"] = derived.mutedText;
            values["--hik-mp-danger"] = derived.danger;
            values["--hik-mp-chev"] = derived.chev;
            values["--hik-mp-focus"] = derived.focus;
            values["--hik-mp-ok-bg"] = derived.okBg;
            values["--hik-mp-ok-text"] = derived.okText;
            values["--hik-mp-warn-bg"] = derived.warnBg;
            values["--hik-mp-warn-text"] = derived.warnText;
            surfaces = [derived.page, derived.surface, derived.nav];
        } else {
            surfaces = fixedSurfaces(root);
        }
        // An unreadable theme colour is replaced by the fallback accent, so the buttons and links are
        // always adjusted on the palette surfaces (the stylesheet fallback is not, on a dark palette).
        var accent = readAccent(root) || FALLBACK_ACCENT;
        var button = pickButton(accent);
        values["--hik-mp-accent"] = button.background;
        values["--hik-mp-accent-hover"] = button.hover;
        values["--hik-mp-accent-active"] = button.active;
        values["--hik-mp-on-accent"] = button.text;
        values["--hik-mp-link"] = pickLink(accent, surfaces);
        // Border of the primary buttons: the accent when it stands out from the surfaces (3:1), otherwise
        // the link colour, which reaches 4.5:1 on them. A very dark primary on a dark page keeps its
        // readable text, and its outline stays visible.
        var buttonRgb = parseColor(button.background).slice(0, 3);
        values["--hik-mp-accent-edge"] = visibleOn(buttonRgb, surfaces) ? button.background : values["--hik-mp-link"];
        var css = {};
        Object.keys(values).forEach(function (name) {
            var text = typeof values[name] === "string" ? values[name] : toCss(values[name]);
            if (isUsable(parseColor(text))) {
                css[name] = text;
            }
        });
        // All or nothing for a mode: a partially derived palette would mix two appearances.
        if (mode === "native" && TOKENS.some(function (name) { return !css[name]; })) {
            return;
        }
        Object.keys(css).forEach(function (name) {
            root.style.setProperty(name, css[name]);
        });
    }

    var api = {
        MIN_RATIO: MIN_RATIO,
        parseColor: parseColor,
        luminance: luminance,
        contrast: contrast,
        pickButton: pickButton,
        pickLink: pickLink,
        deriveNative: deriveNative,
    };
    global.HikMpColours = api;

    function start() {
        var root = global.document.getElementById("wrapwrap");
        if (root && root.classList.contains("hik-mp-on")) {
            apply(root);
        }
    }

    // The script may run before the wrapper is parsed (it is deferred in the head): wait for it then.
    if (global.document && global.document.getElementById) {
        if (global.document.readyState === "loading") {
            global.document.addEventListener("DOMContentLoaded", start);
        } else {
            start();
        }
    }
})(typeof window !== "undefined" ? window : globalThis);
