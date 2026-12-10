// Contrast check of the colours computed by static/src/js/mobile_portal_theme.js.
// Run from the module folder (needs Node.js, no browser, no Odoo):
//     node tests/js/contrast_check.js
// Checks, on sweeps of colours:
// - every produced value is a valid opaque rgb() (never NaN, never transparent);
// - button text reaches 4.5:1 on the button background, hover and active included;
// - the accent used as text reaches 4.5:1 on the page, the surface and the navigation bars;
// - the derived native palette keeps the main text and the secondary text at 4.5:1 on every surface.
// This proves the arithmetic only. The rendered result is checked in the browser recipe.

"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");

const file = path.join(__dirname, "..", "..", "static", "src", "js", "mobile_portal_theme.js");
const sandbox = {};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(file, "utf8"), sandbox, { filename: file });
const api = sandbox.HikMpColours;
if (!api) {
    console.error("HikMpColours not exported");
    process.exit(1);
}

const MIN = 4.5;
const CSS_RGB = /^rgb\(\d+, \d+, \d+\)$/;
const LIGHT = [[255, 255, 255], [244, 245, 247], [255, 255, 255]];
const DARK = [[0, 0, 0], [22, 22, 22], [0, 0, 0]];
const STEP = 17; // 16 levels per channel
const NATIVE_STEP = 51; // 6 levels per channel for the native backgrounds
let checked = 0;
const failures = [];

function rgbOf(css) {
    return api.parseColor(css).slice(0, 3);
}

function check(condition, message) {
    checked += 1;
    if (!condition) failures.push(message);
}

// 1. Accent sweep: button and accent-as-text, on fixed palettes.
for (let r = 0; r <= 255; r += STEP) {
    for (let g = 0; g <= 255; g += STEP) {
        for (let b = 0; b <= 255; b += STEP) {
            const accent = [r, g, b];
            const label = `accent rgb(${r}, ${g}, ${b})`;
            const button = api.pickButton(accent);
            for (const key of ["text", "background", "hover", "active"]) {
                check(CSS_RGB.test(button[key]), `${label} invalid css ${key}: ${button[key]}`);
            }
            const text = rgbOf(button.text);
            for (const key of ["background", "hover", "active"]) {
                check(api.contrast(text, rgbOf(button[key])) >= MIN, `${label} button ${key}`);
            }
            for (const [name, surfaces] of [["light", LIGHT], ["dark", DARK]]) {
                const linkCss = api.pickLink(accent, surfaces);
                check(CSS_RGB.test(linkCss), `${label} invalid css link ${name}: ${linkCss}`);
                for (const surface of surfaces) {
                    check(api.contrast(rgbOf(linkCss), surface) >= MIN, `${label} link on ${name} surface`);
                }
            }
        }
    }
}

// 2. Native sweep: derived palette from every native background and text colour.
const levels = [];
for (let v = 0; v <= 255; v += NATIVE_STEP) levels.push(v);
const texts = [[0, 0, 0], [255, 255, 255], [17, 17, 17], [90, 90, 90]];
for (const r of levels) for (const g of levels) for (const b of levels) {
    for (const nativeText of texts) {
        const native = [r, g, b];
        const label = `native rgb(${r}, ${g}, ${b}) text ${nativeText.join(",")}`;
        const derived = api.deriveNative(native, nativeText);
        const backgrounds = [derived.page, derived.surface, derived.nav];
        for (const key of ["page", "surface", "nav", "text", "muted", "border", "hover"]) {
            check(CSS_RGB.test(api.toCss ? api.toCss(derived[key]) : `rgb(${derived[key].join(", ")})`),
                `${label} invalid ${key}`);
        }
        for (const surface of backgrounds) {
            check(api.contrast(derived.text, surface) >= MIN, `${label}: text below 4.5:1`);
            check(api.contrast(derived.muted, surface) >= MIN, `${label}: muted below 4.5:1`);
        }
        // Tokens that the native appearance derives too (they used to keep the light fallback values).
        const track = derived.mutedBg;
        for (const key of ["mutedBg", "mutedText", "danger", "chev", "focus", "okBg", "okText", "warnBg", "warnText"]) {
            check(Array.isArray(derived[key]) && derived[key].length === 3, `${label}: ${key} not derived`);
        }
        check(api.contrast(derived.text, track) >= MIN, `${label}: text on the segment track`);
        check(api.contrast(derived.mutedText, track) >= MIN, `${label}: muted text on the track`);
        check(api.contrast(derived.danger, derived.surface) >= MIN, `${label}: danger on the surface`);
        check(api.contrast(derived.danger, derived.page) >= MIN, `${label}: danger on the page`);
        check(api.contrast(derived.danger, track) >= MIN, `${label}: danger on the track`);
        check(api.contrast(derived.chev, derived.surface) >= MIN, `${label}: chevron on the surface`);
        check(api.contrast(derived.focus, derived.page) >= MIN, `${label}: focus on the page`);
        check(api.contrast(derived.okText, derived.okBg) >= MIN, `${label}: ok badge`);
        check(api.contrast(derived.warnText, derived.warnBg) >= MIN, `${label}: warning badge`);
        // Accent as text on the derived surfaces, for the same native palette.
        for (const accent of [[11, 94, 215], [156, 0, 0], [245, 183, 0], [229, 58, 7]]) {
            const linkCss = api.pickLink(accent, backgrounds);
            check(CSS_RGB.test(linkCss), `${label} link css ${linkCss}`);
            for (const surface of backgrounds) {
                check(api.contrast(rgbOf(linkCss), surface) >= MIN, `${label}: link on derived surface`);
            }
        }
    }
}

console.log(`Checked ${checked} colour assertions, ${failures.length} failed`);
failures.slice(0, 20).forEach((line) => console.log("  " + line));
process.exit(failures.length ? 1 : 0);
