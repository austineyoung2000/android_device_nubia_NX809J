# Experimental RR17 RedMagic Control presentation
Base: NX809J production device aa2cd59ccf9a8db131cb677b8fe1414789f79409.
Settings base: 379d714d2be631cdbdb755b85d2f83481559dcf5.
Candidate Settings: 634427bcfd968a67e936b78d907ae880c7ee4223.
Animation renderer and display/battery framework pin remains 4e46ee4609940aaeaec2036f4cd80f5015bed8d2.

## Design and compatibility
- Retains IronShing's original RedMagicControl package, priv-app, shared UID, persistent application, boot receivers, services, tiles, permissions, values, callback behavior and hardware backend.
- RemixerHubView and HomepagePalette informed the 26dp accent-gradient category cards and section banners. All eleven categories use the same themed controls, with the platform palette and no fixed RedMagic brand accent.
- Native widget types and listeners are retained intentionally. Material-style switch and seekbar drawables, single-choice dialogs, grouped rows, picker layouts and buttons are presentation replacements, not new settings storage.
- Day/night, accent, typography, resolution/density, safe system-bar and cutout insets; portrait/landscape and larger text adapt the category grid.
- New local page navigation reads RR's master/category toggles, direction-specific window style and speed through the pinned framework's RrAnimationStyle. It uses viewAnimator (including surface masks and outgoing destruction semantics) and honors disabled animation scale. Regular dialogs use the existing framework Dialog integration. No new global settings writes, SystemUI changes, QS/Recents changes or framework animation patches.
- Settings-only exposure via EXTRA_SETTINGS, top_level_device_settings and the dedicated hidden-until-populated category. RR Expressive V2 uses its standard device bar directly below Remixer. Classic, Original, V1 and desktop use the dedicated adjacent category. No launcher intent.
- No kernel/vendor/ODM/SM8850 changes. The original RedMagicControl Android.bp is unchanged; no external UI libraries added.

## Source audit performed
- Compared original implementation byte-for-byte after normalizing only the visual widget constructors, custom adapter layouts, theme colors, section/navigation helpers, navigation copy and a palette refresh guard.
- Compared onCreate control builders, inline hardware callbacks, defaults and option values after normalizing page destination names and headers; all retained in source order.
- The original manifest excluding SettingsActivity is unchanged as XML. Original app build target unchanged.
- Validated all new XML, resource references, and Settings homepage group placement. Verified the framework animation helper methods and SettingsLib tile keys in their pinned sources.
- A full Soong build, rendering, animation verification and hardware regression on NX809J are still required. Do not promote until tested.

## Device test
1. Settings homepage: locate RedMagic Control/Device Settings directly below Remixer; tap it. Verify no launcher icon, tiles and privacy deep-links still open their respective controls.
2. Inspect all eleven pages; change accents (including monochrome), switch light/dark, verify both supported resolutions and increased font size. Reopen from Settings and verify palette updates and no clipping.
3. Test enter/exit separately in Animation Studio (Zoom, Slide, Pixel Dissolve, Fracture, other selected effects), speeds, off and zero animation scale; rapid Back and app rotation should leave the destination visible and interactive.
4. Test each existing fan/pump, charge cooling/separation, GPU/NPU/touch, lighting, triggers/slider, haptics, display/desktop, audio, privacy, wake gestures, battery and advanced control. Compare raw property values, daemon behavior and charging audit against the production baseline. No changed thresholds or backend settings expected.
5. Confirm stock status-bar/padding, UDC/Dynamic Island, native V5 display modes and existing OTA battery/charging behavior are unaffected.
