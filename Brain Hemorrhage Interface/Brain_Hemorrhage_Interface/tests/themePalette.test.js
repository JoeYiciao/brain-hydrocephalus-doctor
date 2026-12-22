import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const darkThemeCss = readFileSync(
    new URL("../src/styles/neuroflow-dark-theme.css", import.meta.url),
    "utf8",
);
const redesignCss = readFileSync(
    new URL("../src/styles/neuroflow-redesign.css", import.meta.url),
    "utf8",
);

const toHsl = ([red, green, blue]) => {
    const [r, g, b] = [red, green, blue].map((channel) => channel / 255);
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const lightness = (max + min) / 2;

    if (max === min) {
        return { hue: 0, saturation: 0, lightness };
    }

    const delta = max - min;
    const saturation = lightness > 0.5
        ? delta / (2 - max - min)
        : delta / (max + min);
    let hue;

    if (max === r) hue = (g - b) / delta + (g < b ? 6 : 0);
    else if (max === g) hue = (b - r) / delta + 2;
    else hue = (r - g) / delta + 4;

    return { hue: hue * 60, saturation, lightness };
};

const colorLiterals = [
    ...darkThemeCss.matchAll(/#[0-9a-f]{6}\b/gi),
    ...darkThemeCss.matchAll(/rgba?\(\s*\d+\s*,\s*\d+\s*,\s*\d+(?:\s*,\s*[\d.]+)?\s*\)/gi),
].map((match) => match[0].toLowerCase());

const toRgb = (literal) => {
    if (literal.startsWith("#")) {
        return [
            Number.parseInt(literal.slice(1, 3), 16),
            Number.parseInt(literal.slice(3, 5), 16),
            Number.parseInt(literal.slice(5, 7), 16),
        ];
    }

    return literal.match(/\d+/g).slice(0, 3).map(Number);
};

const getToken = (name) => {
    const match = darkThemeCss.match(new RegExp(`--${name}:\\s*(#[0-9a-f]{6});`, "i"));
    assert.ok(match, `missing hexadecimal color token --${name}`);
    return match[1].toLowerCase();
};

const relativeLuminance = (literal) => {
    const channels = toRgb(literal).map((channel) => {
        const normalized = channel / 255;
        return normalized <= 0.04045
            ? normalized / 12.92
            : ((normalized + 0.055) / 1.055) ** 2.4;
    });

    return (0.2126 * channels[0]) + (0.7152 * channels[1]) + (0.0722 * channels[2]);
};

const contrastRatio = (first, second) => {
    const lighter = Math.max(relativeLuminance(first), relativeLuminance(second));
    const darker = Math.min(relativeLuminance(first), relativeLuminance(second));
    return (lighter + 0.05) / (darker + 0.05);
};

test("dark theme compatibility layer contains no saturated legacy blue palette", () => {
    const legacyBlueColors = [...new Set(colorLiterals.filter((literal) => {
        const { hue, saturation } = toHsl(toRgb(literal));
        return hue >= 185 && hue <= 235 && saturation >= 0.35;
    }))];

    assert.deepEqual(
        legacyBlueColors,
        [],
        `legacy blue colors remain in dark theme: ${legacyBlueColors.join(", ")}`,
    );
});

test("dark shell tokens use the Morandi palette", () => {
    assert.equal(getToken("bg-app"), "#16201e");
    assert.equal(getToken("bg-panel"), "#1c2926");
    assert.equal(getToken("bg-sidebar"), "#192522");
    assert.equal(getToken("accent-primary"), "#91b5aa");
    assert.equal(getToken("accent-secondary"), "#8cabb3");
    assert.match(darkThemeCss, /--primary-blue:\s*var\(--accent-primary\);/);
    assert.match(darkThemeCss, /--accent-cyan:\s*var\(--accent-secondary\);/);
    assert.doesNotMatch(darkThemeCss, /#06141f|#20c9ff|#8be6ff/i);
});

test("transparent palette variants derive from semantic color tokens", () => {
    const repeatedPaletteChannels = [
        "145, 181, 170",
        "176, 206, 197",
        "28, 41, 38",
        "232, 238, 235",
        "111, 144, 135",
        "25, 37, 34",
        "74, 97, 89",
        "22, 32, 30",
        "36, 51, 47",
        "48, 69, 63",
    ];

    for (const channels of repeatedPaletteChannels) {
        assert.doesNotMatch(
            darkThemeCss,
            new RegExp(`rgba\\(\\s*${channels.replaceAll(", ", "\\s*,\\s*")}\\s*,`, "i"),
            `transparent palette color ${channels} should reference a semantic token`,
        );
    }

    assert.match(darkThemeCss, /color-mix\(in srgb, var\(--accent-primary\) [\d.]+%, transparent\)/);
    assert.match(darkThemeCss, /color-mix\(in srgb, var\(--line-base\) [\d.]+%, transparent\)/);
    assert.match(darkThemeCss, /color-mix\(in srgb, var\(--surface-raised\) [\d.]+%, transparent\)/);
});

test("dark compatibility rules recolor shared legacy accents", () => {
    assert.match(darkThemeCss, /\.batch-analysis-heading p\s*\{[^}]*color:\s*var\(--primary-blue\);/);
    assert.doesNotMatch(darkThemeCss, /\.analyze-button/);
});

test("dark primary actions meet WCAG AA text contrast", () => {
    const actionInk = getToken("action-ink");
    const actionBackgrounds = [
        getToken("action-bg"),
        getToken("accent-primary"),
        getToken("active-control"),
    ];

    for (const background of actionBackgrounds) {
        assert.ok(
            contrastRatio(actionInk, background) >= 4.5,
            `${actionInk} on ${background} must have at least 4.5:1 contrast`,
        );
    }

    assert.match(darkThemeCss, /\.clinical-theme-option\.active\s*\{[^}]*color:\s*var\(--action-ink\)\s*!important;/);
    assert.match(darkThemeCss, /\.batch-analysis-button\s*\{[^}]*color:\s*var\(--action-ink\);/);
});

test("analysis chrome overrides legacy blue text with Morandi tokens", () => {
    assert.match(
        redesignCss,
        /html\[data-theme="dark"\] \.visualization-titlebar,[\s\S]*color:\s*var\(--nf-muted\);/,
    );
    assert.match(
        redesignCss,
        /html\[data-theme="dark"\] \.hud-overlay\s*\{\s*color:\s*var\(--nf-sage-strong\);\s*\}/,
    );
    assert.match(
        redesignCss,
        /html\[data-theme="dark"\] \.brain-viewer-workspace \.layer-toggle-panel\s*\{[^}]*background:\s*var\(--nf-surface-soft\);[^}]*color:\s*var\(--nf-ink-soft\);/,
    );
});
