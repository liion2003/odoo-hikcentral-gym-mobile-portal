"""Browser recipe of the mobile portal (19.0.1.2.0).

Everything runs inside the test transaction: the website settings, the simulated theme and the
simulated missing features exist only during the test, and are rolled back at the end. The HTTP
server and Chrome share that transaction (HttpCase), so the pages show exactly this configuration.

What is checked, in a real headless Chrome, at 390, 768 and 1280 px:
- computed colours (getComputedStyle, then CDP for states and the no-JavaScript case) of text,
  secondary text, links, buttons, badges, navigation, with WCAG 2.2 AA thresholds;
- hover and active states of the buttons (forced pseudo-states through CDP);
- the layer shown by each scope (phone / tablet / all) and the home screen on "/";
- axe-core on the app layer, when HIK_MP_AXE_JS points to axe.min.js;
- navigation between "/", "/shop" and the app, the payment steps and the language prefixes (HTTP).

Screenshots go to HIK_MP_RECIPE_DIR (default: the Odoo screenshots folder, subfolder hik_mp_recipe).
Nothing is paid, sent by e-mail or sent to HikCentral: only GET requests and page loads are made.
"""

import base64
import json
import os
import re
import time
import uuid
from contextlib import ExitStack, contextmanager

from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser
from odoo.tools import config

TEST_PASSWORD = uuid.uuid4().hex  # generated per run, stored nowhere

WIDTHS = {390: "390x844", 768: "768x1024", 1280: "1280x800"}
NATIVE_PAGES = {"home": "/", "shop": "/shop"}
APP_PAGES = {"app": "/hik-mobile", "book": "/hik-mobile/book?tab=courses"}
CUSTOMER_PAGES = {"account": "/hik-mobile/account", "reservations": "/hik-mobile/reservations"}

# Scenarios. "theme" is simulated by a stylesheet injected before the page scripts run (the real
# theme is not changed). "hide_bookings" simulates missing Fitness and course features by
# overriding _hik_mp_features in the test only; no module is uninstalled.
SCENARIOS = {
    # Live DEV as observed on 2026-12-10: body #000, <main> transparent, primary #e33a07.
    "dev_actual": {
        "label": "DEV observé : body noir, main transparent, primaire #e33a07",
        "devices": "phone", "appearance": "auto", "homepage": False, "fitness": True,
        "hide_bookings": False, "bg": "#000000", "text": "#FFFFFF", "primary": "#e33a07",
    },
    "irongym": {
        "label": "IronGym simulé",
        "devices": "phone", "appearance": "auto", "homepage": "/shop", "fitness": False,
        "hide_bookings": True, "bg": "#0D0D0D", "text": "#FFFFFF", "primary": "#9C0000",
    },
    "hernoy": {
        "label": "Hernoy simulé (thème clair, module par défaut)",
        "devices": "phone", "appearance": "auto", "homepage": False, "fitness": True,
        "hide_bookings": False, "bg": "#FFFFFF", "text": "#111111", "primary": None,
    },
    "primary_light": {
        "label": "Couleur primaire très claire #F5B700",
        "devices": "all", "appearance": "auto", "homepage": False, "fitness": True,
        "hide_bookings": False, "bg": "#FFFFFF", "text": "#111111", "primary": "#F5B700",
    },
    "primary_dark": {
        "label": "Couleur primaire très sombre #1B1B3A, thème sombre",
        "devices": "all", "appearance": "auto", "homepage": False, "fitness": True,
        "hide_bookings": False, "bg": "#0D0D0D", "text": "#FFFFFF", "primary": "#1B1B3A",
    },
    "forced_dark_light_primary": {
        "label": "Apparence Sombre forcée, primaire claire, thème clair",
        "devices": "all", "appearance": "dark", "homepage": False, "fitness": True,
        "hide_bookings": False, "bg": "#FFFFFF", "text": "#111111", "primary": "#F5B700",
    },
}

# Six colour combinations (theme background, theme text, theme primary). Each one is run in the three
# appearances: Clair, Sombre and Selon le thème du site (the palette is then derived from the background).
COLOUR_MATRIX = {
    "white_blue": ("Fond blanc, primaire bleue", "#FFFFFF", "#111111", "#0066FF"),
    "black_red": ("Fond noir, primaire rouge", "#000000", "#FFFFFF", "#C00000"),
    "green_blue": ("Fond vert, primaire bleue", "#2E7D32", "#FFFFFF", "#0066FF"),
    "beige_dark": ("Fond beige, primaire foncée", "#F5F0DC", "#111111", "#1B1B3A"),
    "light_very_light": ("Fond coloré clair, primaire très claire", "#FFF4E0", "#111111", "#FFF8E1"),
    "dark_very_dark": ("Fond coloré sombre, primaire très sombre", "#1A2A3A", "#FFFFFF", "#0A0A14"),
}
APPEARANCES = ("light", "dark", "auto")
for _key, (_label, _bg, _text, _primary) in COLOUR_MATRIX.items():
    SCENARIOS[_key] = {
        "label": _label, "devices": "all", "appearance": "auto", "homepage": False, "fitness": True,
        "hide_bookings": False, "bg": _bg, "text": _text, "primary": _primary,
    }

# In-page measurement. Helpers stay on window.__hikMp for the later evaluations of the same page.
MEASURE_JS = r"""
(() => {
  const C = (s) => { const m = /rgba?\(([^)]+)\)/.exec(s || ''); if (!m) return null;
    const p = m[1].split(/[\s,\/]+/).filter(Boolean).map(parseFloat);
    return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const L = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const R = (a, b) => { const x = L(a), y = L(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const bgOf = (el) => { for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const c = C(getComputedStyle(e).backgroundColor); if (c && c.a >= 0.5) return c; }
    return {r: 255, g: 255, b: 255, a: 1}; };
  const visible = (el) => { const cs = getComputedStyle(el);
    return cs.display !== 'none' && cs.visibility !== 'hidden' && el.getClientRects().length > 0; };
  const hex = (c) => 'rgb(' + [c.r, c.g, c.b].map(Math.round).join(', ') + ')';
  const groups = {
    text: ['.hik-mp-title', '.hik-mp-subtitle', '.hik-mp-card-title', '.hik-mp-row-title',
           '.hik-mp-row > span', '.hik-mp-tile-label', '.hik-mp-seg', '.hik-mp-badge', '.hik-mp-card-kicker'],
    secondary: ['.hik-mp-muted', '.hik-mp-tile-desc'],
    link: ['.hik-mp-link', '.hik-mp-return', '.hik-mp-profile', '.hik-mp-tab > span'],
    button: ['.hik-mp-btn', '.hik-mp-tab.is-center i'],
  };
  window.__hikMp = {R, bgOf, C, visible, hex, groups};
  const out = {checked: 0, failures: [], min: {}};
  for (const [group, sels] of Object.entries(groups)) {
    for (const sel of sels) {
      for (const el of document.querySelectorAll(sel)) {
        if (!visible(el)) continue;
        if (group !== 'button' && !el.textContent.trim()) continue;
        const fg = C(getComputedStyle(el).color);
        const bg = bgOf(el);
        const ratio = R(fg, bg);
        out.checked += 1;
        out.min[group] = Math.min(out.min[group] ?? 99, ratio);
        if (ratio < 4.5) out.failures.push({group, sel, ratio: +ratio.toFixed(2), text: el.textContent.trim().slice(0, 40), fg: hex(fg), bg: hex(bg)});
        // A button must paint its own background: a transparent one is invisible (the 19.0.1.2.0 bug).
        if (group === 'button') {
          const own = C(getComputedStyle(el).backgroundColor);
          if (!own || own.a < 0.5) out.failures.push({group, sel: sel + ' (transparent)', ratio: 0, text: el.textContent.trim().slice(0, 40), fg: hex(fg), bg: 'transparent'});
        }
      }
    }
  }
  // Non-text graphics (WCAG 1.4.11, 3:1): icons and chevrons, and the border of secondary buttons,
  // which is measured against the background around the button, where the border is drawn.
  const graphics = [
    {group: 'icon', min: 3, sels: ['.hik-mp-app .hik-mp-chev', '.hik-mp-app .fa-chevron-right', '.hik-mp-app .fa-chevron-left',
      '.hik-mp-row .fa', '.hik-mp-tile i', '.hik-mp-tab > i', '.hik-mp-app .hik-mp-link i']},
    {group: 'border', min: 3, sels: ['.hik-mp-app .btn-outline-primary']},
    // A primary button is visible when its fill or its border stands out from the surrounding background.
    {group: 'edge', min: 3, sels: ['.hik-mp-app .btn-primary.hik-mp-btn']},
  ];
  for (const {group, min, sels} of graphics) {
    for (const sel of sels) {
      for (const el of document.querySelectorAll(sel)) {
        if (!visible(el)) continue;
        const outside = bgOf(el.parentElement || el);
        const style = getComputedStyle(el);
        const colour = group === 'border' ? C(style.borderTopColor) : C(style.color);
        const widthOk = group !== 'border' || parseFloat(style.borderTopWidth) >= 1;
        let ratio = R(colour, outside);
        if (group === 'edge') {
          ratio = Math.max(R(C(style.backgroundColor), outside), R(C(style.borderTopColor), outside));
        }
        out.checked += 1;
        out.min[group] = Math.min(out.min[group] ?? 99, ratio);
        if (!widthOk || ratio < min) out.failures.push({group, sel, ratio: +ratio.toFixed(2),
          text: el.textContent.trim().slice(0, 40), fg: hex(colour), bg: hex(outside)});
      }
    }
  }
  const root = document.getElementById('wrapwrap');
  const tab = document.querySelector('.hik-mp-tabbar');
  const header = document.querySelector('header#top');
  const home = document.querySelector('.hik-mp-home-shell');
  out.theme = root ? (root.className.match(/hik-mp-theme-\w+/) || ['none'])[0] : 'no-wrapwrap';
  out.layout = {tabbar: !!tab && visible(tab), header: !!header && visible(header), home: !!home && visible(home)};
  out.noHorizontalOverflow = document.documentElement.scrollWidth <= window.innerWidth;
  const css = getComputedStyle(root || document.documentElement);
  out.tokens = {accent: css.getPropertyValue('--hik-mp-accent').trim(),
                onAccent: css.getPropertyValue('--hik-mp-on-accent').trim(),
                link: css.getPropertyValue('--hik-mp-link').trim()};
  return out;
})()
"""

# Every visible button of the page: its own painted background (alpha), its border, and the contrast
# of its text against what is really painted behind it (its own background, or the surface around).
BUTTONS_JS = r"""
(() => { const H = window.__hikMp;
  return Array.from(document.querySelectorAll('.hik-mp-btn')).filter(H.visible).map((el) => {
    const s = getComputedStyle(el);
    const fg = H.C(s.color);
    const own = H.C(s.backgroundColor);
    const painted = H.bgOf(el);
    return {text: el.textContent.trim(), cls: el.className, ownAlpha: own ? own.a : 0,
            ratio: +H.R(fg, painted).toFixed(2), border: parseFloat(s.borderTopWidth),
            borderColor: s.borderTopColor, fg: H.hex(fg), bg: H.hex(painted)};
  }); })()
"""


# What a visitor sees of the site chrome: header, app layer (top bar, bottom navigation, home screen),
# and the native layout values that must not change on desktop.
DESKTOP_JS = r"""
(() => {
  const q = (s) => document.querySelector(s);
  const shown = (el) => !!el && getComputedStyle(el).display !== 'none';
  const wrap = q('#wrapwrap');
  return {header: shown(q('header#top')), tabbar: shown(q('.hik-mp-tabbar')), topbar: shown(q('.hik-mp-topbar')),
          home: shown(q('.hik-mp-home-shell')), wrapClass: wrap.className.includes('hik-mp-on'),
          wrapBg: getComputedStyle(wrap).backgroundColor, mainBg: getComputedStyle(q('main')).backgroundColor,
          mainPaddingBottom: getComputedStyle(q('main')).paddingBottom};
})()
"""

# Palette actually applied: the theme class, the page token the browser computes on the wrapper, and
# the native background (body) it must reproduce in the "Selon le thème du site" appearance.
NATIVE_PALETTE_JS = r"""
(() => {
  const wrap = document.querySelector('#wrapwrap');
  const s = getComputedStyle(wrap);
  return {theme: (wrap.className.match(/hik-mp-theme-[a-z]+/) || [''])[0],
          page: s.getPropertyValue('--hik-mp-page').trim(),
          bodyBg: getComputedStyle(document.body).backgroundColor,
          scriptRan: typeof window.HikMpColours === 'object'};
})()
"""


def _theme_script(bg, text, primary, extra=""):
    """Stylesheet injected as early as the document exists (before the page scripts measure it).

    ``extra`` adds native rules, for example the background of <main> in the detection tests."""
    root_vars = "--o-color-1:%s;" % primary if primary else ""
    css = ":root{%s} body{background:%s !important;color:%s !important} %s" % (
        root_vars, bg, text, extra)
    return (
        "(function(){var css=%s;"
        "function attach(){var s=document.createElement('style');s.textContent=css;"
        "document.documentElement.appendChild(s);}"
        "if(document.documentElement){attach();}else{"
        "new MutationObserver(function(_,o){if(document.documentElement){attach();o.disconnect();}})"
        ".observe(document,{childList:true,subtree:true});}})();" % json.dumps(css)
    )


def _contrast(a, b):
    def lum(rgb):
        channels = [c / 255 for c in rgb]
        channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _rgb(text):
    """Channels of a colour as the browser serialises it (rgb()/rgba() or a hex literal)."""
    text = text.strip()
    if text.startswith("#"):
        digits = text[1:]
        return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))
    numbers = re.findall(r"[\d.]+", text)
    return tuple(int(float(n)) for n in numbers[:3])


@tagged("post_install", "-at_install", "hik_gym_mobile_portal", "browser")
class TestMobilePortalBrowser(HttpCase):
    """Visual recipe and navigation checks, transactional (no change kept on the DEV website)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref("website.default_website")
        cls.output = os.environ.get("HIK_MP_RECIPE_DIR") or os.path.join(config["screenshots"], "hik_mp_recipe")
        os.makedirs(cls.output, exist_ok=True)
        cls.customer = cls.env["res.users"].create({
            "name": "Recette Client Mobile",
            "login": "recipe.client.mobile@example.com",
            "password": TEST_PASSWORD,
            "group_ids": [(6, 0, [cls.env.ref("base.group_portal").id])],
        })
        cls.axe_js = os.environ.get("HIK_MP_AXE_JS")
        cls.report = {"scenarios": {}, "navigation": {}, "axe": {}}

    @classmethod
    def tearDownClass(cls):
        # The report is written before the rollback, so the figures survive the test run.
        path = os.path.join(cls.output, "report.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(cls.report, handle, ensure_ascii=False, indent=2)
        super().tearDownClass()

    # Configuration of a scenario (inside the transaction) -------------------------

    def _apply(self, key):
        cfg = SCENARIOS[key]
        self.website.write({
            "hik_mp_enabled": True,
            "hik_mp_devices": cfg["devices"],
            "hik_mp_appearance": cfg["appearance"],
            "homepage_url": cfg["homepage"] or False,
            "hik_mp_show_fitness": cfg["fitness"],
        })
        # The override is installed once; each scenario only changes the flag it reads.
        self._hide_bookings = cfg["hide_bookings"]
        if not getattr(self, "_features_patched", False):
            real = type(self.website)._hik_mp_features
            test = self

            def features(site):
                data = real(site)
                if test._hide_bookings:
                    data.update(fitness=False, courses=False, reservations=False)
                return data

            self.patch(type(self.website), "_hik_mp_features", features)
            self._features_patched = True
        return cfg

    # Browser helpers -------------------------------------------------------------

    @contextmanager
    def _browser(self, width, login=None, theme=None, scripts=True):
        self.browser_size = WIDTHS[width]
        browser = ChromeBrowser(self, headless=True)
        with self.allow_requests(browser=browser), ExitStack() as stack:
            stack.callback(browser.stop)
            if login:
                self.authenticate(login, TEST_PASSWORD, browser=browser)
            else:
                self.authenticate(None, None, browser=browser)
            self.cr.flush()
            self.cr.clear()
            if theme:
                browser._websocket_request("Page.addScriptToEvaluateOnNewDocument", params={"source": theme})
            if not scripts:
                browser._websocket_request("Emulation.setScriptExecutionDisabled", params={"value": True})
            yield browser

    def _open(self, browser, path):
        browser.navigate_to(self.base_url() + path, wait_stop=True)
        self._settle(browser)

    def _settle(self, browser, timeout=5):
        """Wait until no CSS transition or animation runs: colours are measured on the final values."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            # CSS transitions only: an endless animation of the website (a spinner, for example) must not block.
            running = self._eval(browser, "document.getAnimations().filter(a => a.transitionProperty).length")
            if not running:
                return
            time.sleep(0.2)
        self.fail("animations still running after %s s" % timeout)

    def _eval(self, browser, expression):
        result = browser._websocket_request("Runtime.evaluate", params={
            "expression": expression, "returnByValue": True, "awaitPromise": True,
        }, timeout=30)
        return result["result"].get("value")

    def _shot(self, browser, scenario, width, name):
        folder = os.path.join(self.output, scenario)
        os.makedirs(folder, exist_ok=True)
        data = browser._websocket_request("Page.captureScreenshot", params={"format": "png"}, timeout=30)["data"]
        path = os.path.join(folder, "%s-%s.png" % (width, name))
        with open(path, "wb") as handle:
            handle.write(base64.b64decode(data))
        return path

    def _expected_app_layer(self, devices, width):
        """Native pages show the app layer only on the configured screens."""
        if devices == "phone":
            return width < 768
        if devices == "tablet":
            return width <= 1024
        return True

    # Visual recipe ---------------------------------------------------------------

    def test_visual_recipe_scenarios_widths_and_contrast(self):
        failures = []
        runs = []
        for base in SCENARIOS:
            # The colour combinations are run in each of the three appearances.
            for appearance in (APPEARANCES if base in COLOUR_MATRIX else (None,)):
                runs.append((base, appearance))
        for base, appearance in runs:
            key = base if appearance is None else "%s-%s" % (base, appearance)
            cfg = self._apply(base)
            if appearance:
                self.website.hik_mp_appearance = appearance
            theme = _theme_script(cfg["bg"], cfg["text"], cfg["primary"])
            scenario = {"label": cfg["label"], "appearance": appearance or cfg["appearance"], "widths": {}}
            for width in WIDTHS:
                entry = {}
                with self._browser(width, theme=theme) as browser:
                    for name, path in {**NATIVE_PAGES, **APP_PAGES}.items():
                        self._open(browser, path)
                        result = self._eval(browser, MEASURE_JS)
                        shot = self._shot(browser, key, width, name)
                        entry[name] = {"result": result, "screenshot": shot}
                        failures += [dict(f, scenario=key, width=width, page=name) for f in result["failures"]]
                        if name in NATIVE_PAGES:
                            # "/" and "/shop" keep the configured scope: the app layer shows only there.
                            expected = self._expected_app_layer(cfg["devices"], width)
                            self.assertEqual(result["layout"]["tabbar"], expected,
                                             "%s %s %s: navigation layer" % (key, width, name))
                        self.assertTrue(result["noHorizontalOverflow"], "%s %s %s: horizontal scroll" % (key, width, name))
                with self._browser(width, login=self.customer.login, theme=theme) as browser:
                    for name, path in CUSTOMER_PAGES.items():
                        self._open(browser, path)
                        result = self._eval(browser, MEASURE_JS)
                        shot = self._shot(browser, key, width, name)
                        entry[name] = {"result": result, "screenshot": shot}
                        failures += [dict(f, scenario=key, width=width, page=name) for f in result["failures"]]
                scenario["widths"][width] = entry
            self.report["scenarios"][key] = scenario
            self.env.invalidate_all()
        self.assertEqual(failures, [], "contrast failures (4.5:1 minimum): %s" % failures[:10])

    def test_desktop_and_disabled_portal_leave_the_native_site_unchanged(self):
        """Phone-only portal on desktop, and portal disabled: the native site renders as before."""
        cfg = self._apply("irongym")  # phone only, homepage /shop
        theme = _theme_script(cfg["bg"], cfg["text"], cfg["primary"])
        measured = {}
        for state in ("enabled", "disabled"):
            self.website.hik_mp_enabled = state == "enabled"
            for path in ("/", "/shop"):
                with self._browser(1280, theme=theme) as browser:
                    self._open(browser, path)
                    measured[(state, 1280, path)] = self._eval(browser, DESKTOP_JS)
                    self._shot(browser, "desktop-" + state, 1280, path.strip("/") or "home")
                if state == "disabled":
                    with self._browser(390, theme=theme) as browser:
                        self._open(browser, path)
                        measured[(state, 390, path)] = self._eval(browser, DESKTOP_JS)
                        self._shot(browser, "disabled", 390, path.strip("/") or "home")
        self.report["desktop_and_disabled"] = {"%s-%s-%s" % key: value for key, value in measured.items()}
        for path in ("/", "/shop"):
            enabled = measured[("enabled", 1280, path)]
            disabled = measured[("disabled", 1280, path)]
            self.assertTrue(enabled["header"], "%s: site header shown on desktop" % path)
            self.assertFalse(enabled["tabbar"] or enabled["topbar"] or enabled["home"],
                             "%s: no app layer on desktop with a phone-only portal" % path)
            self.assertEqual(enabled["wrapBg"], disabled["wrapBg"], "%s: wrapper not painted on desktop" % path)
            self.assertEqual(enabled["mainBg"], disabled["mainBg"], "%s: <main> unchanged on desktop" % path)
            self.assertEqual(enabled["mainPaddingBottom"], disabled["mainPaddingBottom"],
                             "%s: no bottom padding on desktop" % path)
            self.assertFalse(disabled["wrapClass"], "%s: no portal class when disabled" % path)
            phone_disabled = measured[("disabled", 390, path)]
            self.assertTrue(phone_disabled["header"] and not phone_disabled["tabbar"], "%s: native phone page" % path)
            self.assertFalse(phone_disabled["home"], "%s: no home screen when disabled" % path)
        self.website.hik_mp_enabled = True

    def _button_states(self, browser):
        """Every visible .hik-mp-btn, in the normal, hover and active states (pseudo-states forced via CDP)."""
        self._eval(browser, MEASURE_JS)  # defines the helpers BUTTONS_JS uses
        browser._websocket_request("DOM.enable")
        browser._websocket_request("CSS.enable")
        document = browser._websocket_request("DOM.getDocument", params={"depth": 0})
        nodes = browser._websocket_request("DOM.querySelectorAll", params={
            "nodeId": document["root"]["nodeId"], "selector": ".hik-mp-btn"})["nodeIds"]
        states = {}
        for state in ("normal", "hover", "active"):
            for node in nodes:
                browser._websocket_request("CSS.forcePseudoState", params={
                    "nodeId": node, "forcedPseudoClasses": [] if state == "normal" else [state]})
            self._settle(browser)
            states[state] = self._eval(browser, BUTTONS_JS)
        for node in nodes:
            browser._websocket_request("CSS.forcePseudoState", params={"nodeId": node, "forcedPseudoClasses": []})
        return states

    def _check_buttons(self, label, states):
        problems = []
        for state, buttons in states.items():
            if buttons is None:
                problems.append("%s %s: the buttons could not be measured" % (label, state))
                continue
            if not buttons:
                problems.append("%s %s: no visible button" % (label, state))
            for button in buttons:
                where = "%s %s %r" % (label, state, button["text"])
                if button["ownAlpha"] < 0.5:
                    problems.append("%s: transparent background" % where)
                if button["ratio"] < 4.5:
                    problems.append("%s: contrast %s < 4.5 (text %s on %s)" % (
                        where, button["ratio"], button["fg"], button["bg"]))
                if "btn-outline" in button["cls"] and button["border"] < 1:
                    problems.append("%s: outline button without border" % where)
        return problems

    def test_visitor_login_and_signup_buttons_are_visible(self):
        """« Se connecter » (primary) and « Créer un compte » (outline) on the visitor home, per palette."""
        problems = []
        for key in ("dev_actual", "primary_light", "primary_dark", "forced_dark_light_primary"):
            cfg = self._apply(key)
            theme = _theme_script(cfg["bg"], cfg["text"], cfg["primary"])
            with self._browser(390, theme=theme) as browser:
                self._open(browser, "/hik-mobile")
                self._eval(browser, MEASURE_JS)
                states = self._button_states(browser)
            self.report["scenarios"].setdefault(key, {})["buttons"] = states
            problems += self._check_buttons(key, states)
            names = {b["text"] for b in states["normal"]}
            self.assertIn("Se connecter", names, key)
        self.assertEqual(problems, [], "button problems: %s" % problems[:10])

    def test_selon_le_theme_reproduces_the_native_background(self):
        """"Selon le thème du site": the page token equals the native background the browser computes.

        Six combinations: white, black, green, beige, light coloured and dark coloured backgrounds.
        The palette is read from the native colours, never from a class or a luminance threshold.
        """
        results = {}
        for key, (label, bg, text, primary) in COLOUR_MATRIX.items():
            expected = bg
            self._apply("dev_actual")
            self.website.hik_mp_appearance = "auto"
            with self._browser(390, theme=_theme_script(bg, text, primary)) as browser:
                self._open(browser, "/hik-mobile")
                measured = self._eval(browser, NATIVE_PALETTE_JS)
                states = self._button_states(browser)
            results[label] = measured
            self.assertTrue(measured["scriptRan"], "%s: the theme script must run before the measure" % label)
            self.assertEqual(measured["theme"], "hik-mp-theme-native", label)
            self.assertEqual(_rgb(measured["page"]), _rgb(expected), label)
            self.assertEqual(_rgb(measured["page"]), _rgb(measured["bodyBg"]), label)
            self.assertEqual(self._check_buttons(primary, states), [], label)
        self.report["selon_le_theme"] = results

    def test_fixed_appearances_ignore_the_native_background(self):
        """Clair and Sombre: the same fixed palette whatever the theme background is."""
        results = {}
        for appearance, expected in (("light", "rgb(255, 255, 255)"), ("dark", "rgb(0, 0, 0)")):
            for bg in ("#2E7D32", "#F5F0DC"):
                self._apply("dev_actual")
                self.website.hik_mp_appearance = appearance
                with self._browser(390, theme=_theme_script(bg, "#111111", "#0066FF")) as browser:
                    self._open(browser, "/hik-mobile")
                    measured = self._eval(browser, NATIVE_PALETTE_JS)
                key = "%s on %s" % (appearance, bg)
                results[key] = measured
                self.assertNotEqual(measured["theme"], "hik-mp-theme-native", key)
                self.assertEqual(_rgb(measured["page"]), _rgb(expected), key)
        self.report["fixed_appearances"] = results

    def test_invalid_or_transparent_primary_falls_back_to_valid_tokens(self):
        """A theme colour the browser cannot use must not reach the buttons as NaN or transparent."""
        results = {}
        for primary in ("transparent", "notacolour"):
            self._apply("dev_actual")
            with self._browser(390, theme=_theme_script("#000000", "#FFFFFF", primary)) as browser:
                self._open(browser, "/hik-mobile")
                result = self._eval(browser, MEASURE_JS)
                states = self._button_states(browser)
            results[primary] = result["tokens"]
            for name, value in result["tokens"].items():
                self.assertNotIn("NaN", value, "%s %s" % (primary, name))
            self.assertEqual(result["tokens"]["accent"], "#0b5ed7", primary)
            self.assertEqual(self._check_buttons(primary, states), [], primary)
        self.report["invalid_primary"] = results

    def test_javascript_unavailable_uses_the_fallback_palette(self):
        # Scripts disabled: the theme stylesheet (itself a script) is not injected either, so the page
        # is measured as a plain light site, and only the module's CSS fallbacks are involved.
        self._apply("primary_light")
        with self._browser(390, scripts=False) as browser:
            self._open(browser, "/hik-mobile")
            browser._websocket_request("DOM.enable")
            browser._websocket_request("CSS.enable")
            document = browser._websocket_request("DOM.getDocument", params={"depth": 0})
            node = browser._websocket_request("DOM.querySelector", params={
                "nodeId": document["root"]["nodeId"], "selector": ".hik-mp-btn"})["nodeId"]
            style = browser._websocket_request("CSS.getComputedStyleForNode", params={"nodeId": node})
            values = {item["name"]: item["value"] for item in style["computedStyle"]}
            self._shot(browser, "no_javascript", 390, "app")
        bg, fg = _rgb(values["background-color"]), _rgb(values["color"])
        ratio = _contrast(fg, bg)
        self.report["no_javascript"] = {"background": values["background-color"], "color": values["color"],
                                        "ratio": round(ratio, 2)}
        self.assertGreaterEqual(ratio, 4.5, "fallback button %s on %s" % (values["color"], values["background-color"]))

    # Axe -------------------------------------------------------------------------

    def test_axe_core_on_the_app_layer(self):
        if not self.axe_js or not os.path.isfile(self.axe_js):
            self.report["axe"] = {"status": "skipped: set HIK_MP_AXE_JS to axe.min.js"}
            self.skipTest("axe-core not available (HIK_MP_AXE_JS not set)")
        with open(self.axe_js, encoding="utf-8") as handle:
            axe_source = handle.read()
        cfg = self._apply("irongym")
        theme = _theme_script(cfg["bg"], cfg["text"], cfg["primary"])
        serious = []
        for width in (390, 1280):
            with self._browser(width, theme=theme) as browser:
                for path in ("/", "/hik-mobile"):
                    self._open(browser, path)
                    self._eval(browser, axe_source)
                    result = self._eval(browser, """
                        axe.run('.hik-mp-app', {resultTypes: ['violations']}).then(r => r.violations.map(v => ({
                          id: v.id, impact: v.impact, nodes: v.nodes.map(n => ({
                            target: n.target.join(' '), summary: n.failureSummary.slice(0, 300)}))})))
                    """)
                    self.report["axe"]["%s-%s" % (width, path)] = result
                    serious += [dict(v, width=width, path=path) for v in result
                                if v["impact"] in ("serious", "critical")]
                    # Violations of the native site (outside .hik-mp-app) are not in this list by design:
                    # the scope is the app layer, the native pages are measured by the scenarios.
        self.assertEqual(serious, [], "axe serious or critical violations in the app layer")

    # Navigation (HTTP, GET only) -------------------------------------------------

    def test_navigation_home_shop_app_without_loop(self):
        self._apply("irongym")
        homepage_before = self.website.homepage_url
        routes = {}
        for path in ("/", "/shop", "/hik-mobile", "/hik-mobile/book", "/shop/cart", "/web/login", "/contactus"):
            response = self.url_open(path, allow_redirects=False)
            routes[path] = {"status": response.status_code, "location": response.headers.get("Location")}
        self.report["navigation"]["routes"] = routes
        for path in ("/", "/shop", "/hik-mobile"):
            self.assertLess(routes[path]["status"], 300, path)  # no redirection loop
            self.assertIsNone(routes[path]["location"], path)
        # IronGym simulation: reservations are hidden, so the booking page is really not available.
        self.assertEqual(routes["/hik-mobile/book"]["status"], 404, "booking page hidden with the feature")

        home = self.url_open("/").text
        shop = self.url_open("/shop").text
        # "/" is rerouted by Odoo to /shop (homepage_url): the home screen must still be shown on "/".
        self.assertIn("hik-mp-home-shell", home, "home screen on /")
        self.assertNotIn("hik-mp-home-shell", shop, "shop is never home")
        self.assertNotIn(" hik-mp-home ", shop, "shop page does not carry the home class")
        self.assertIn("/hik-mobile", shop, "the app bar links back to the app from the shop")
        self.assertEqual(self.website.homepage_url, homepage_before, "homepage setting unchanged")

    def test_navigation_click_home_shop_and_back(self):
        """Real clicks: home -> catalogue (native) -> app home, with no redirection loop."""
        self._apply("irongym")
        with self._browser(390) as browser:
            self._open(browser, "/")
            self.assertTrue(self._eval(browser, "!!document.querySelector('.hik-mp-home-shell')"), "home on /")
            self._click(browser, "a[href='/shop']")
            self._wait_path(browser, "/shop")
            self.assertFalse(self._eval(browser, "!!document.querySelector('.hik-mp-home-shell')"),
                             "/shop is the native catalogue")
            self.assertTrue(self._eval(browser, "!!document.querySelector('.hik-mp-tabbar')"),
                            "the app navigation is available from the catalogue")
            self._click(browser, ".hik-mp-tabbar a[href='/hik-mobile']")
            self._wait_path(browser, "/hik-mobile")
            self.assertTrue(self._eval(browser, "!!document.querySelector('.hik-mp-app-page')"),
                            "the app home is shown on /hik-mobile")
            # No loop: the page stays where it was after a short delay.
            time.sleep(1)
            self.assertEqual(self._eval(browser, "location.pathname"), "/hik-mobile", "no redirection loop")
            self.report["navigation"]["clicks"] = "home -> /shop -> /hik-mobile"

    def _click(self, browser, selector):
        clicked = self._eval(browser, """(() => { const el = document.querySelector(%s);
            if (!el) { return false; } setTimeout(() => el.click(), 0); return true; })()""" % json.dumps(selector))
        self.assertTrue(clicked, "element to click: %s" % selector)

    def _wait_path(self, browser, path, timeout=30):
        deadline = time.time() + timeout
        state = None
        while time.time() < deadline:
            try:
                state = self._eval(browser, "location.pathname + '|' + document.readyState")
            except Exception:  # the page is being replaced by the navigation
                state = None
            if state and state == path + "|complete":
                return
            time.sleep(0.3)
        self.fail("expected %s, last state %s" % (path, state))

    def test_payment_steps_have_no_app_layer(self):
        self._apply("irongym")
        for path in ("/shop/cart", "/shop/checkout", "/shop/payment", "/my/payment_method"):
            response = self.url_open(path, allow_redirects=False)
            self.assertLess(response.status_code, 500, path)
            self.assertNotIn("hik-mp-tabbar", response.text, path)
            self.assertNotIn("hik-mp-topbar", response.text, path)

    def test_language_prefixes_keep_the_shop_native(self):
        self._apply("irongym")
        codes = self.env["res.lang"].search([("active", "=", True)]).mapped("url_code")
        self.report["navigation"]["languages"] = codes
        for code in codes:
            for path in ("/%s/shop" % code, "/%s/" % code):
                response = self.url_open(path, allow_redirects=False)
                self.assertLess(response.status_code, 500, path)
                if path.endswith("/shop"):
                    self.assertNotIn("hik-mp-home-shell", response.text, path)

    def test_login_and_signup_pages_are_untouched(self):
        self._apply("irongym")
        for path in ("/web/login", "/web/signup"):
            response = self.url_open(path, allow_redirects=False)
            self.assertLess(response.status_code, 500, path)
