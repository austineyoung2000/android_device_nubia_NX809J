# NX809J stock-height status bar + UDC Island

This change was originally tested on a separate candidate stacked on battery V4,
then promoted to the NX809J production branches by the maintainer.
It keeps the original bootable kernel, vendor/ODM, V5 display pins, guarded
resolution flow, recovery battery patch and charging ownership policy.

- Framework parent: `0c6998ab9ee5b934de7d8907e673dcbc4514e182`
- Framework candidate: `4e46ee4609940aaeaec2036f4cd80f5015bed8d2`
- Device parent: `47828450fce00c4368fdbcec7774c6be7075520e`
- Install one of the two identical manifest aliases in an NX809J-only workspace.

## Intended upright portrait geometry

| Mode | Logical panel | Height | Default edge target | Estimated UDC center |
|---|---|---:|---:|---:|
| Max | 1216 x 2688 | 107 px | 36 px | (608, 70) |
| High | 1064 x 2352 | 94 px | 31 px | (532, 61.25) |

The 33dp stock height and 11dp normal horizontal padding were previously audited at
520dpi. The two known resolutions scale by 7/8, independent of an Android display
size override. Mandatory cutout, waterfall, rounded-corner and active privacy
insets take precedence over the horizontal target. The unused privacy-dot space
is reclaimed only when the privacy-item controller reports no active items; the
original privacy chip and dot geometry is preserved. Release is delayed for the
hide animation. All three Remixer offsets continue to be signed; actual motion
stops at a drawable safety boundary. Unknown display geometry and other devices
fall back to their existing resource path.

RR Island first uses real hardware cutout information. Only the opted-in upright
NX809J has a fallback to the previously audited stock fake-notch mask estimate
(center y=70, radius=42 native pixels). No fake DisplayCutout is injected. This is
not a claim of direct camera sensor detection. The 42px stock mask extends below
the 107px bar, so the Island's drawn ring is fitted smaller around the estimated
center, including stroke and user ring scale; the UDC hardware and mask code are
not modified. The camera-clock, V5 display stack, and Pixel branches are untouched.

## Validation checklist from the original candidate

Source geometry arithmetic was exercised in 48,265 assertions including both
resolutions, signed offsets, nested padding, corner clearance and ring fitting.
This is a mathematical check, not an Android compilation or a runtime test.

1. Build and boot using the existing NX809J battery V4 workflow with this manifest.
2. At Max, reset the three status bar padding controls to 0. Confirm the bar and
   app inset are approximately 107px, subject to real safety insets.
3. Switch through the existing guarded High mode. Confirm the app inset is about
   94px. Repeat Max -> High -> Max without restarting SystemUI.
4. In each mode try start and end offsets 0, -1, -5, -10, -30, +10, +30; test
   top signed adjustments with both default and enlarged font size. Confirm the
   battery percentage, clock, dual rows, lockscreen, and icons never clip.
5. Enable camera/mic privacy use with negative end padding. The dot must remain
   unobscured, then the icons should reclaim unused space after the dot disappears.
6. Trigger an Island media/activity pill and its ring in both modes. Test the
   centered anchor, UI scale, larger ring, vertical offset, and real camera use.
7. Rotate and test landscape, and check that the existing full display resolution,
   refresh, Enhanced HDR and QMS behavior remain unchanged.
8. Continue the existing battery V4 regression; no battery values or recovery
   behavior were changed by this stacked candidate.

Read-only comparison commands on device (run at each resolution):

```sh
su -c 'wm size; wm density; cmd display get-active-mode 0; dumpsys window displays'
su -c 'dumpsys activity service com.android.systemui/.SystemUIService StatusBarInsetsProvider'
```

## December 29 promotion record

The stacked candidate compiled, passed signed UPDATE packaging and booted. The
maintainer reported that UDC camera and Dynamic Island worked well and the build
worked as expected; the battery V4 report verified all 20 live signed arithmetic
samples. The maintainer explicitly approved promotion to `nx809j-rr17`.
The exact inset values and individual privacy/padding/rotation/HDR/QMS checklist
results were not separately instrumented in the uploaded battery log; retain the
checklist for follow-up. Recovery battery UI percentage remains physically unverified.
