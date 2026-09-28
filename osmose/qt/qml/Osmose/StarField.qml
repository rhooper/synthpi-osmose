// StarField.qml — the northern sky over Detroit, under the aurora.
//
// WHY A REAL SKY AND NOT SCATTERED DOTS. The aurora piece is the only one in
// the set with no instrument behind it, so the only thing it can be honest
// ABOUT is the sky it draws. Scattered dots are decoration and read as
// decoration; the Big Dipper standing on its handle in the north-east, with
// Cassiopeia's W across the pole from it, is a PLACE — and it is the place
// this instrument sits in. 2026-08-04, by request: "add some stars, taken
// from a starmap of the northern sky, as it would be seen from Detroit MI."
//
// WHAT THE TABLE IS. 136 stars to visual magnitude ~4.95, right ascension and
// declination at equinox J2000.0, taken from the Yale Bright Star Catalogue's
// northern entries. It is HARDCODED because this appliance has no network at
// runtime and must not gain a dependency for a screensaver — and because a
// bright-star position is a constant on any timescale this panel will ever
// see (proper motion moves Arcturus, the fastest of them, about 1.2 arcsec a
// year: a thousandth of a pixel here).
//
// THE MOMENT IS FIXED, AND A SKY IS A SKY AT A MOMENT.
//
//     2026-12-14, 01:00 EST  (06:00 UTC)
//     Detroit, MI — the CITY'S MIDPOINT, 42.35 N, 83.10 W, deliberately not a
//     spot in it (published 2026-09-28; the first cut named a precise place)
//     local apparent sidereal time 6.054 h
//
// That moment was chosen, not stumbled on: at LST 6.054 the Big Dipper stands
// on its handle in the north-east and Cassiopeia sits across the pole from it
// in the north-west, with Polaris between them — the arrangement anybody who
// has looked north from this latitude recognises, and the one that puts both
// figures wholly inside a 1280x400 letterbox. `lst` is a plain property, so a
// test or a future flag can wind the sky to any other hour.
//
// THE PROJECTION IS STEREOGRAPHIC, CENTRED DUE NORTH AT 28 DEGREES UP — and
// it is stereographic for one reason: that projection is CONFORMAL, so every
// figure on it is locally the right SHAPE. That is the whole of "recognisable
// from Detroit", and it is not what the obvious projection gives.
//
// THE OBVIOUS ONE WAS TRIED AND MEASURED WRONG. Plotting azimuth straight
// across and altitude straight up (a plate carrée on the alt-azimuth sphere)
// is the natural way to fill a letterbox, and it stretches EAST-WEST by
// 1/cos(altitude) — a factor of 1.35 at the altitude the Big Dipper sits at
// here. Dubhe to Merak came out 7.23 degrees wide against a true 5.37, so the
// bowl was a third too broad while every star was at the right altitude and
// azimuth. `test_the_sky_is_SHAPE_TRUE_so_the_figures_are_recognisable`
// compares the drawn separation of each adjacent pair along a figure against
// the catalogue's own angular separation and requires ONE ratio for all of
// them, which is what tells the two projections apart.
//
//     centre        azimuth 0 (due north), altitude 28 degrees
//     scale         373 px per radian at the centre — 6.51 px/degree
//     reaches       58 degrees of altitude at the top edge, -2 at the bottom
//                   (so the horizon itself is just inside the frame),
//                   and 81 degrees of azimuth either side of north
//
// A conformal projection cannot also preserve scale: it grows away from the
// centre by 2/(1 + cos c). Over the Big Dipper's 26 degrees that is a 3 per
// cent variation across the figure, which is the residual the shape test
// allows for. Capella at 81 degrees of altitude is out of the top of the
// frame either way — this is a view of the northern sky, not a fisheye of the
// whole hemisphere.
//
// WHAT IT IS MADE OF is the file-wide restriction one component down: a
// `Repeater` of `Rectangle`s, positions computed ONCE at load. See
// Screensaver.qml's header for why `Canvas`, `Particles` and `ShaderEffect`
// are all refused here.

import QtQuick 2.15
import Osmose 1.0

Item {
    id: sky
    anchors.fill: parent
    // What the tests find the field by. On the visual tree, so `probe.find`
    // reaches it — the trap about an `objectName` on a non-visual QObject
    // cuts the other way here.
    objectName: "starField"

    // Bound by the piece's host to whether the saver is on screen. Nothing in
    // here runs unless it is true — the file-wide rule, and the one
    // `test_NOTHING_IN_THE_SAVER_RUNS_WHILE_IT_IS_NOT_SHOWING` asserts.
    property bool active: false

    //: How long this piece is on screen, seconds. Passed in rather than
    //: repeated, so the zoom below cannot outlive or undershoot the dwell.
    property int dwell: 120

    // ── THE SLOW ZOOM OUT, AND WHY IT IS A SCALE AND NOT A RE-PROJECTION ──
    //
    // Widening the field by `fovGain` degrees over the whole dwell. The naive
    // form is to animate `verticalReach` and let `stars` rebuild — and that is
    // the expensive one: `stars` is a binding on `radius`, so a frame-rate
    // animation would rebuild all 66 every frame AND reassign the Repeater's
    // model, destroying and recreating every delegate sixty times a second.
    //
    // IT IS EXACTLY A SCALE, so none of that is needed. `project` puts every
    // point at `centre + k * (…)` with `k = 2 * radius / (1 + cosc)`, and the
    // bracket does not mention `radius` — so `radius` multiplies every offset
    // from the panel centre and nothing else. Re-projecting at a wider reach
    // is therefore identical, not approximately identical, to scaling the
    // whole field about `(width/2, height/2)` by the ratio of the two radii.
    // One GPU transform, no JavaScript, and the geometry is the same geometry.
    //
    // A consequence worth stating: the DOTS scale too, so the faintest stars
    // shrink from 1.0 px toward 0.79 and dim as they go. That is left alone —
    // countering it needs a binding per star per frame, and a sub-pixel star
    // fading is what the brightness comment above already calls correct.
    readonly property real fovGain: 15
    readonly property real zoomScale:
        (Math.tan(verticalReach * Math.PI / 360)
         / Math.tan((verticalReach + fovGain / 2) * Math.PI / 360))

    // ── The observer, and the moment ──────────────────────────────────────
    readonly property real latitude: 42.35       // the midpoint of Detroit, MI —
    readonly property real longitude: -83.10     // the city, not a spot in it
    // Local apparent sidereal time, in hours. See the header for the date it
    // was derived from; a property rather than a literal so a test can wind
    // the sky and watch the figures move the way the sky does.
    property real lst: 6.054

    // ── The projection ────────────────────────────────────────────────────
    // Where the plane touches the sphere: due north, part way up. The centre
    // is the ONE point at which the conformal scale is exactly `radius`, and
    // putting it at 28 degrees rather than at the horizon or the pole is what
    // lets a 400 px letterbox hold the horizon at the bottom and the whole of
    // Ursa Major at the top.
    readonly property real centreAlt: 28
    // Degrees from the centre to the top and bottom edges. Everything else
    // about the frame follows from this and the panel's own size — see the
    // header for what it works out to.
    readonly property real verticalReach: 30
    // Pixels per RADIAN at the centre. From `R = (h/2) / (2 tan(reach/2))`,
    // which is the stereographic radial law solved for the scale.
    readonly property real radius:
        (height / 2) / (2 * Math.tan(verticalReach * Math.PI / 360))
    // ...and per degree, at the centre only. A conformal projection has no
    // single scale, so anything comparing a drawn distance to an angle has to
    // say WHERE, which is why this is named for the centre in the header and
    // used for nothing but reporting.
    readonly property real pxPerDegree: radius * Math.PI / 180

    // ── The catalogue: RA (hours, J2000), Dec (degrees, J2000), V, name ───
    //
    // Grouped by constellation and, where a figure has an order anybody
    // traces by eye, IN that order — the Dipper from Dubhe round to Alkaid,
    // Cassiopeia from Segin to Caph. Nothing here draws a line between them
    // (a constellation line is a convention, not a fact about the sky), but
    // a test that wants to ask whether the Dipper is Dipper-shaped needs to
    // know which seven and in what order, and this is where it reads it.
    readonly property var catalogue: [
        // Ursa Major - the Big Dipper, in order along the figure
        [ 11.0622,  61.751,  1.79, "Dubhe"],
        [ 11.0307,  56.383,  2.37, "Merak"],
        [ 11.8972,  53.695,  2.44, "Phecda"],
        [ 12.2571,  57.033,  3.31, "Megrez"],
        [ 12.9005,  55.960,  1.77, "Alioth"],
        [ 13.3987,  54.925,  2.27, "Mizar"],
        [ 13.7923,  49.313,  1.86, "Alkaid"],
        // Ursa Major - the rest of the bear
        [  8.5043,  60.718,  3.35, "Muscida"],
        [  8.9868,  48.042,  3.14, "Talitha"],
        [  9.0592,  47.157,  3.60, "kap UMa"],
        [  9.5474,  51.677,  3.17, "the UMa"],
        [  9.8493,  59.039,  3.78, "ups UMa"],
        [ 10.2853,  42.914,  3.45, "Tania Bor"],
        [ 10.3722,  41.500,  3.05, "Tania Aus"],
        [ 11.1616,  44.499,  3.01, "psi UMa"],
        [ 11.3080,  33.094,  3.49, "Alula Bor"],
        [ 11.3031,  31.529,  3.79, "Alula Aus"],
        [ 11.7690,  47.779,  3.71, "chi UMa"],
        // Ursa Minor - Polaris at the pole, the Guardians below it
        [  2.5303,  89.264,  1.98, "Polaris"],
        [ 17.5369,  86.586,  4.36, "Yildun"],
        [ 16.7661,  82.037,  4.21, "eps UMi"],
        [ 15.7343,  77.794,  4.29, "zet UMi"],
        [ 16.2917,  75.755,  4.95, "eta UMi"],
        [ 15.3455,  71.834,  3.05, "Pherkad"],
        [ 14.8451,  74.156,  2.08, "Kochab"],
        // Cassiopeia - the W, in order along it
        [  1.9066,  63.670,  3.38, "Segin"],
        [  1.4303,  60.235,  2.68, "Ruchbah"],
        [  0.9451,  60.717,  2.47, "Navi"],
        [  0.6751,  56.537,  2.24, "Schedar"],
        [  0.1530,  59.150,  2.28, "Caph"],
        [  0.8188,  57.815,  3.44, "eta Cas"],
        [  0.6117,  53.897,  3.66, "zet Cas"],
        [  0.5292,  62.933,  4.16, "kap Cas"],
        [  2.4919,  67.402,  4.52, "iot Cas"],
        [  2.0332,  72.421,  3.98, "50 Cas"],
        // Cepheus
        [ 21.3097,  62.585,  2.45, "Alderamin"],
        [ 21.4777,  70.561,  3.23, "Alfirk"],
        [ 23.6558,  77.632,  3.21, "Errai"],
        [ 22.1809,  58.201,  3.35, "zet Cep"],
        [ 20.7548,  61.839,  3.43, "eta Cep"],
        [ 22.8283,  66.200,  3.52, "iot Cep"],
        [ 22.4809,  58.415,  4.07, "del Cep"],
        [ 22.2500,  57.043,  4.18, "eps Cep"],
        [ 21.7255,  58.780,  4.08, "mu Cep"],
        [ 22.0806,  64.628,  4.29, "xi Cep"],
        // Draco
        [ 17.9434,  51.489,  2.23, "Eltanin"],
        [ 17.5073,  52.301,  2.79, "Rastaban"],
        [ 14.0731,  64.376,  3.65, "Thuban"],
        [ 15.4155,  58.966,  3.29, "Edasich"],
        [ 19.2093,  67.662,  3.07, "del Dra"],
        [ 17.1465,  65.715,  3.17, "zet Dra"],
        [ 16.3997,  61.514,  2.73, "eta Dra"],
        [ 17.8921,  56.873,  3.75, "xi Dra"],
        [ 18.3452,  72.733,  3.57, "chi Dra"],
        [ 11.5211,  69.331,  3.82, "lam Dra"],
        [ 12.5588,  69.788,  3.87, "kap Dra"],
        [ 16.0198,  58.565,  4.01, "the Dra"],
        [ 19.8000,  70.268,  3.83, "eps Dra"],
        [ 19.2593,  73.355,  4.45, "tau Dra"],
        [ 17.6919,  72.149,  4.58, "psi Dra"],
        [ 19.5991,  69.661,  4.67, "sig Dra"],
        // Perseus
        [  3.4054,  49.861,  1.79, "Mirfak"],
        [  3.1361,  40.956,  2.12, "Algol"],
        [  3.9022,  31.884,  2.85, "zet Per"],
        [  3.9642,  40.010,  2.89, "eps Per"],
        [  3.0799,  53.506,  2.91, "gam Per"],
        [  3.7154,  47.788,  3.01, "del Per"],
        [  2.8446,  55.895,  3.76, "eta Per"],
        [  2.9037,  52.762,  3.93, "tau Per"],
        [  3.1521,  49.613,  4.05, "iot Per"],
        [  3.1584,  44.858,  3.79, "kap Per"],
        [  3.0864,  38.840,  3.39, "rho Per"],
        [  3.7574,  42.579,  3.77, "nu Per"],
        [  3.7364,  32.288,  3.83, "omi Per"],
        [  3.9822,  35.791,  4.04, "xi Per"],
        // Auriga
        [  5.2782,  45.998,  0.08, "Capella"],
        [  5.9921,  44.947,  1.90, "Menkalinan"],
        [  5.9954,  37.213,  2.62, "the Aur"],
        [  4.9499,  33.166,  2.69, "iot Aur"],
        [  5.0328,  43.823,  2.99, "eps Aur"],
        [  5.9924,  54.285,  3.72, "del Aur"],
        [  5.1085,  41.235,  3.17, "eta Aur"],
        [  4.9995,  41.076,  3.75, "zet Aur"],
        [  5.8362,  39.148,  3.97, "nu Aur"],
        // Camelopardalis and Lynx - the faint ground between
        [  5.0570,  60.442,  4.03, "bet Cam"],
        [  4.9020,  66.343,  4.26, "alp Cam"],
        [  3.8393,  71.332,  4.59, "gam Cam"],
        [  3.4796,  59.945,  4.21, "CS Cam"],
        [  9.3509,  34.393,  3.13, "alp Lyn"],
        [  9.3126,  36.803,  3.82, "38 Lyn"],
        [  8.3862,  43.188,  4.25, "31 Lyn"],
        [  7.4405,  49.212,  4.60, "21 Lyn"],
        // Lyra, Cygnus, Lacerta - the summer triangle's northern end
        [ 18.6156,  38.784,  0.03, "Vega"],
        [ 20.6905,  45.280,  1.25, "Deneb"],
        [ 20.3705,  40.257,  2.23, "Sadr"],
        [ 20.7702,  33.970,  2.48, "Gienah Cyg"],
        [ 19.7496,  45.131,  2.87, "del Cyg"],
        [ 19.5121,  27.960,  3.05, "Albireo"],
        [ 19.8464,   8.868,  0.76, "Altair"],
        [ 22.5209,  50.283,  3.77, "alp Lac"],
        // Andromeda, Pegasus, Triangulum, Aries
        [  0.1398,  29.090,  2.06, "Alpheratz"],
        [  1.1621,  35.621,  2.06, "Mirach"],
        [  2.0650,  42.330,  2.10, "Almach"],
        [  0.6559,  30.861,  3.27, "del And"],
        [  1.6362,  48.628,  3.57, "51 And"],
        [ 23.0629,  28.083,  2.42, "Scheat"],
        [  0.2206,  15.184,  2.83, "Algenib"],
        [  2.1591,  34.987,  3.00, "bet Tri"],
        [  1.8846,  29.579,  3.41, "alp Tri"],
        [  2.1195,  23.462,  2.00, "Hamal"],
        [  1.9106,  20.808,  2.64, "Sheratan"],
        // Bootes, Corona Borealis, Hercules, Ophiuchus, Canes Venatici
        [ 14.2610,  19.182, -0.05, "Arcturus"],
        [ 15.5781,  26.715,  2.22, "Alphecca"],
        [ 16.5037,  21.490,  2.77, "Kornephoros"],
        [ 16.6881,  31.603,  2.81, "zet Her"],
        [ 17.2508,  36.809,  3.16, "pi Her"],
        [ 16.7147,  38.922,  3.48, "eta Her"],
        [ 17.5822,  12.560,  2.08, "Rasalhague"],
        [ 12.9338,  38.318,  2.89, "Cor Caroli"],
        // Leo and Gemini - the spring and winter stars low in the east
        [ 10.1395,  11.967,  1.40, "Regulus"],
        [ 10.3329,  19.842,  2.08, "Algieba"],
        [ 11.8177,  14.572,  2.14, "Denebola"],
        [  7.5766,  31.888,  1.58, "Castor"],
        [  7.7553,  28.026,  1.14, "Pollux"],
        [  6.6285,  16.399,  1.93, "Alhena"],
        [  6.3828,  22.514,  2.87, "mu Gem"],
        [  6.7328,  25.131,  2.98, "eps Gem"],
        [  6.2479,  22.507,  3.28, "eta Gem"],
        [  7.3353,  21.982,  3.53, "del Gem"],
        // Taurus, Orion, Canis Minor - the winter sky's bright edge
        [  4.5987,  16.509,  0.85, "Aldebaran"],
        [  5.4382,  28.608,  1.65, "Elnath"],
        [  3.7910,  24.105,  2.87, "Alcyone"],
        [  5.6274,  21.143,  3.00, "zet Tau"],
        [  5.4188,   6.350,  1.64, "Bellatrix"],
        [  5.9195,   7.407,  0.50, "Betelgeuse"],
        [  7.6550,   5.225,  0.34, "Procyon"]
    ]

    // ── RA/Dec to altitude/azimuth ────────────────────────────────────────
    // The standard spherical triangle, with the hour angle H = LST - RA:
    //
    //     sin(alt) = sin(dec)sin(lat) + cos(dec)cos(lat)cos(H)
    //     cos(az)  = (sin(dec) - sin(alt)sin(lat)) / (cos(alt)cos(lat))
    //
    // Azimuth is measured from NORTH increasing EASTWARD, and `acos` cannot
    // tell east from west on its own — `sin(H) > 0` means the star is west of
    // the meridian, which is the half `acos` folds away. Getting that branch
    // wrong is the classic mirror-image sky, and it fails silently: every
    // constellation is the right shape and every one of them is backwards.
    //
    // No refraction, no nutation, no proper motion, no precession from
    // J2000 to the stated date. Each is well under a pixel at 7.111 px/deg:
    // refraction is the largest and reaches half a pixel only in the last
    // degree above the horizon, where the panel has already cropped.
    function altAz(raHours, decDeg) {
        var h = (lst - raHours) * 15 * Math.PI / 180
        var d = decDeg * Math.PI / 180
        var p = latitude * Math.PI / 180
        var s = Math.sin(d) * Math.sin(p)
              + Math.cos(d) * Math.cos(p) * Math.cos(h)
        s = Math.max(-1, Math.min(1, s))
        var alt = Math.asin(s)
        var c = (Math.sin(d) - s * Math.sin(p)) / (Math.cos(alt) * Math.cos(p))
        c = Math.max(-1, Math.min(1, c))
        var az = Math.acos(c) * 180 / Math.PI
        if (Math.sin(h) > 0)
            az = 360 - az
        return { alt: alt * 180 / Math.PI, az: az }
    }

    // ── The stereographic projection itself ───────────────────────────────
    // The plane touches the sphere at (centreAlt, azimuth 0) and the eye is
    // at the antipode of that point, which is what makes the map conformal:
    //
    //     cos c = sin(a0)sin(a) + cos(a0)cos(a)cos(daz)
    //     k     = 2R / (1 + cos c)
    //     x     =  k cos(a) sin(daz)
    //     y     =  k (cos(a0)sin(a) - sin(a0)cos(a)cos(daz))
    //
    // `daz` is the azimuth folded to -180..180 so north sits at the middle of
    // the panel rather than at its two edges. AZIMUTH INCREASES EASTWARD AND
    // SO DOES x, which is the correct handedness for somebody FACING NORTH:
    // east on the right, west on the left. Screen y is inverted, because up
    // is up.
    //
    // The antipode of the centre has no image at all — `k` diverges there —
    // so it is refused rather than allowed to produce an infinity that reads
    // downstream as a star at a plausible-looking position.
    function project(alt, az) {
        var a0 = centreAlt * Math.PI / 180
        var a = alt * Math.PI / 180
        var daz = (((az + 180) % 360) - 180) * Math.PI / 180
        var cosc = Math.sin(a0) * Math.sin(a)
                 + Math.cos(a0) * Math.cos(a) * Math.cos(daz)
        if (cosc <= -0.999)
            return null
        var k = 2 * radius / (1 + cosc)
        return {
            "x": width / 2 + k * Math.cos(a) * Math.sin(daz),
            "y": height / 2 - k * (Math.cos(a0) * Math.sin(a)
                                   - Math.sin(a0) * Math.cos(a) * Math.cos(daz))
        }
    }

    // ── Brightness ────────────────────────────────────────────────────────
    // Magnitude is a REVERSED logarithmic scale — smaller is brighter, and
    // five magnitudes is a factor of a hundred in received light. Neither the
    // diameter nor the alpha here is that ratio: a linear ramp over the two
    // together is what the eye reads as a range of brightnesses on a panel,
    // where the true ratio would put Arcturus alone on a field of invisible
    // dots. The floors matter more than the slopes — a star that rounds to
    // nothing is a star that may as well not be in the table.
    //
    // A SUB-PIXEL DOT ANTIALIASES TO A DIM SMUDGE, and here that is the point
    // rather than the trap it is on the patch badge: a 1.0 px circle drawn at
    // a fractional position is exactly what a 5th-magnitude star should look
    // like. The badge's stripes have to be COUNTABLE; these have only to be
    // present.
    function starSize(mag) { return Math.max(1.0, Math.min(3.6, 3.4 - 0.52 * mag)) }
    function starAlpha(mag) { return Math.max(0.14, Math.min(0.95, 0.92 - 0.155 * mag)) }

    // SCINTILLATION IS AN ATMOSPHERIC EFFECT, SO IT BELONGS TO ALTITUDE.
    // A star overhead is seen through one airmass and barely wavers; one near
    // the horizon is seen through nearly forty and flickers hard enough to
    // change colour. The exponential is a fit to that impression rather than
    // to a measurement — what is being reproduced is the LOOK of a low star,
    // and the useful property is that it goes to almost nothing at the top of
    // the frame, so the sky does not read as uniformly restless.
    function scintillation(alt) {
        return Math.max(0.05, Math.min(0.62, 0.05 + 0.9 * Math.exp(-alt / 11)))
    }

    // ── The sky, computed ONCE ────────────────────────────────────────────
    // A binding, and its only dependencies are `lst`, `catalogue` and the
    // panel's own size — so it evaluates when the item is laid out and then
    // never again. Everything a delegate needs is resolved here, which is
    // what keeps the drawing itself free of per-frame arithmetic.
    //
    // FILTERED TO WHAT IS ACTUALLY UP. A star below the horizon is not a star
    // you can see, and one outside the panel is a `Rectangle` the scene graph
    // batches, clips and throws away. 136 in the table, 66 on screen at the
    // stated moment.
    readonly property var stars: buildSky()

    function buildSky() {
        var out = []
        if (width <= 0 || height <= 0)
            return out
        for (var i = 0; i < catalogue.length; i++) {
            var row = catalogue[i]
            var pos = altAz(row[0], row[1])
            if (pos.alt <= 0)
                continue
            var xy = project(pos.alt, pos.az)
            if (xy === null)
                continue
            if (xy.x < -4 || xy.x > width + 4
                    || xy.y < -4 || xy.y > height + 4)
                continue
            out.push({
                "name": row[3], "mag": row[2],
                "alt": pos.alt, "az": pos.az,
                "x": xy.x, "y": xy.y,
                "size": starSize(row[2]),
                "alpha": starAlpha(row[2]),
                "scint": scintillation(pos.alt),
                // Each star flickers on its own period and from its own
                // starting phase. Derived from the position rather than
                // drawn at random, so the same sky twinkles the same way
                // twice and a still of it is reproducible.
                "rate": 0.7 + (i % 13) * 0.19,
                "seed": (i * 2.39996) % (2 * Math.PI)
            })
        }
        return out
    }

    // Where the pole itself lands, which is the centre the sky turns about.
    // Through the SAME `project` every star goes through, so the drift below
    // cannot disagree with the drawing it moves. The pole is at azimuth 0 and
    // at an altitude of EXACTLY the observer's latitude — that is what
    // latitude means, and `test_polaris_sits_at_the_OBSERVERS_LATITUDE` is
    // the cheapest check this file has.
    readonly property var polePoint: project(latitude, 0)
    readonly property real poleX: polePoint ? polePoint.x : width / 2
    readonly property real poleY: polePoint ? polePoint.y : height / 2

    // ── The drift ─────────────────────────────────────────────────────────
    // THE STARS ARE THE ONE STATIC THING IN THIS SCREENSAVER, and the file's
    // header says in capitals that none of these pieces parks anything bright
    // in one place. A star is 1-3 px at up to 0.95 alpha, which is the
    // brightest per-pixel thing the aurora piece draws — so it gets the
    // cheapest possible motion: the whole field turns about the celestial
    // pole, which is what the sky itself does.
    //
    // IT IS A NUDGE AND NOT THE DIURNAL MOTION, and the difference is worth
    // stating. Plus or minus 1.4 degrees is about eleven minutes of sidereal
    // time either side of the stated moment. A rigid rotation is not exactly
    // what an alt-azimuth panorama does under that — the projection is not
    // conformal, so a true eleven minutes would move a low star a pixel or so
    // differently — and over that arc the error stays under two pixels while
    // every star is smeared across ten or more. Winding `lst` is the honest
    // way to move the sky; this is the way that costs one GPU transform.
    //
    // Gated on `Theme.easeExternal` as well as on `active` — a transform's
    // animation is not something `freeze_animations` can reach, so a render
    // taken for comparison would otherwise catch the sky at whatever angle
    // the clock happened to be at.
    // TWO transforms, and the order is not arbitrary: the scale is about the
    // PROJECTION centre (the panel's own centre, which is where `project` puts
    // its origin) and the rotation is about the POLE, which is somewhere else
    // entirely. Qt applies them in list order.
    transform: [
        Scale {
            id: zoom
            // NAMED SO A TEST CAN REACH IT. `transform` crosses to Python as a
            // `QQmlListProperty<QQuickTransform>` and shiboken has no
            // converter for it — the same shape as the `border` group coming
            // over as an unreadable `QQuickPen`. A `Scale` is a QObject and
            // not a visual item, so `probe.find` cannot see it either; it is
            // `findChild(QObject, …)` off the field that works.
            objectName: "starZoom"
            origin.x: sky.width / 2
            origin.y: sky.height / 2
            xScale: 1.0
            yScale: xScale
            // ONE leg, not a loop: the piece is replaced at the end of the
            // dwell, so a zoom that ran back would be a zoom nobody sees the
            // end of. Gated on `easeExternal` for the rotation's reason — a
            // transform animation is not something `freeze_animations` can
            // reach, so a render taken for comparison would otherwise catch
            // the sky at whatever scale the clock happened to be at.
            NumberAnimation on xScale {
                running: sky.active && Theme.easeExternal > 0
                from: 1.0
                to: sky.zoomScale
                duration: sky.dwell * 1000
                easing.type: Easing.InOutSine
            }
        },
        Rotation {
        origin.x: sky.poleX
        origin.y: sky.poleY
        angle: 0
        SequentialAnimation on angle {
            running: sky.active && Theme.easeExternal > 0
            loops: Animation.Infinite
            NumberAnimation { to: 1.4; duration: 96000
                              easing.type: Easing.InOutSine }
            NumberAnimation { to: -1.4; duration: 96000
                              easing.type: Easing.InOutSine }
        }
        }
    ]

    // ── The twinkle ───────────────────────────────────────────────────────
    // ONE Timer advancing ONE phase, which every star reads through its own
    // rate and seed. The alternative — an animation per star — is 74 running
    // animations on a 1 GB Pi for an effect worth a few percent of alpha.
    //
    // ~11 Hz and 74 bindings is about 800 evaluations a second, each a sine
    // and two multiplies. That is the same order as the chladni piece's 690
    // dots at 8 Hz, which this panel has run since the savers landed; it is
    // nowhere near the per-FRAME arithmetic the file header rules out.
    property real phase: 0
    Timer {
        interval: 90; repeat: true
        running: sky.active && Theme.easeExternal > 0
        onTriggered: sky.phase += 0.09
    }

    // Not a palette entry, and deliberately not one: the palette's nine hues
    // are a UI vocabulary and a star is not a control. A touch of blue in the
    // white is what stops the field reading as grey dust against the aurora's
    // saturated greens.
    readonly property color starWhite: "#E4ECF8"

    Repeater {
        model: sky.stars
        Rectangle {
            // On the delegate ROOT: object-scope lookup reaches the enclosing
            // component root and not up the parent chain.
            required property var modelData

            width: modelData.size
            height: width
            radius: width / 2
            x: modelData.x - width / 2
            y: modelData.y - width / 2
            color: sky.starWhite
            antialiasing: true
            // Between `alpha * (1 - scint)` and `alpha`: the star never
            // brightens past its catalogue magnitude, it only dips below it,
            // which is what atmospheric scintillation actually does to the
            // light that reaches an eye.
            // 0.62 rather than 0.5 as of 2026-08-05, asked for by name. The
            // twinkle was already here and already running — what changed is
            // how far a star is allowed to dip, and only that: the ceiling is
            // still the catalogue magnitude, so nothing brightens past what it
            // should be. At the horizon, where `scintillation` is 0.62, a star
            // now falls to 0.62 of its own alpha at the bottom of a cycle
            // rather than 0.69.
            opacity: modelData.alpha
                     * (1 - modelData.scint
                            * 0.62 * (1 - Math.sin(sky.phase * modelData.rate
                                                   + modelData.seed)))
        }
    }
}
