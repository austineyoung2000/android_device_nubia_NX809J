/*
 * SPDX-FileCopyrightText: The Resurrected Remix Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Presentation only. The palette, 26dp hub cards and section banners follow
 * RemixerHubView / HomepagePalette; the hardware widgets keep their framework
 * types so the original RedMagicControl callbacks and value contracts survive.
 */
package com.nubia.rmcontrol;

import android.app.AlertDialog;
import android.content.Context;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ClipDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.InsetDrawable;
import android.graphics.drawable.LayerDrawable;
import android.graphics.drawable.RippleDrawable;
import android.graphics.drawable.StateListDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ListView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.Switch;
import android.widget.TextView;

final class RmControlUi {
    private static final int[] CHECKED = {android.R.attr.state_checked};
    private static final int[] DISABLED = {-android.R.attr.state_enabled};
    private static final int[] DEFAULT = {};
    final Context context;
    final boolean night;
    final int accent, surface, card, text, secondary, outline, accentInk, track;
    private final int cardTop, cardBottom, cardMark;

    RmControlUi(Context context) {
        this.context = context;
        night = (context.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        surface = context.getColor(com.android.internal.R.color.materialColorSurface);
        card = context.getColor(com.android.internal.R.color.materialColorSurfaceBright);
        text = context.getColor(com.android.internal.R.color.materialColorOnSurface);
        secondary = context.getColor(com.android.internal.R.color.materialColorOnSurfaceVariant);
        accent = resolveAccent();
        accentInk = context.getColor(night ? android.R.color.system_accent1_900
                : android.R.color.system_accent1_0);
        outline = context.getColor(night ? android.R.color.system_neutral2_400
                : android.R.color.system_neutral2_500);
        track = context.getColor(night ? android.R.color.system_neutral2_800
                : android.R.color.system_neutral2_100);
        cardTop = context.getColor(android.R.color.system_accent1_700);
        cardBottom = context.getColor(android.R.color.system_accent1_900);
        cardMark = context.getColor(android.R.color.system_accent1_200);
    }

    boolean samePalette(RmControlUi other) {
        return night == other.night && accent == other.accent && surface == other.surface
                && card == other.card && text == other.text && secondary == other.secondary
                && outline == other.outline && track == other.track && accentInk == other.accentInk
                && cardTop == other.cardTop && cardBottom == other.cardBottom
                && cardMark == other.cardMark;
    }

    private int resolveAccent() {
        TypedValue value = new TypedValue();
        if (context.getTheme().resolveAttribute(android.R.attr.colorAccent, value, true)) {
            if (value.resourceId != 0) return context.getColor(value.resourceId);
            if (value.type >= TypedValue.TYPE_FIRST_COLOR_INT
                    && value.type <= TypedValue.TYPE_LAST_COLOR_INT) return value.data;
        }
        return context.getColor(night ? android.R.color.system_accent1_200
                : android.R.color.system_accent1_600);
    }

    int dp(int value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }

    private int alpha(int color, int a) {
        return (color & 0x00ffffff) | (a << 24);
    }

    GradientDrawable shape(int color, int radius, int width, int height) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(radius));
        if (width > 0 && height > 0) d.setSize(dp(width), dp(height));
        return d;
    }

    Drawable pressable(Drawable fill, int radius, int ripple) {
        return new RippleDrawable(ColorStateList.valueOf(ripple), fill,
                shape(Color.WHITE, radius, 0, 0));
    }

    private Drawable gradient() {
        GradientDrawable d = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{cardTop, cardBottom});
        d.setCornerRadius(dp(26));
        return d;
    }

    TextView label(CharSequence value, int size, int color, boolean strong) {
        TextView t = new TextView(context);
        t.setText(value);
        t.setTextSize(size);
        t.setTextColor(color);
        if (strong) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    LinearLayout column() {
        LinearLayout l = new LinearLayout(context);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private ImageView icon(int res, int size) {
        ImageView i = new ImageView(context);
        i.setImageResource(res);
        i.setImageTintList(ColorStateList.valueOf(cardMark));
        i.setLayoutParams(new LinearLayout.LayoutParams(dp(size), dp(size)));
        i.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return i;
    }

    /** Remixer-style category cards: artwork, title, summary, rounded tonal gradient. */
    View category(String title, String summary, int res, Runnable open) {
        LinearLayout tile = column();
        tile.setPadding(dp(14), dp(16), dp(14), dp(16));
        tile.setMinimumHeight(dp(160));
        tile.setBackground(pressable(gradient(), 26, 0x33ffffff));
        ImageView image = icon(res, 48);
        tile.addView(image);
        TextView name = label(title, 17, Color.WHITE, true);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        titleParams.topMargin = dp(12);
        tile.addView(name, titleParams);
        tile.addView(label(summary, 13, 0xffe5e5e5, false));
        tile.setFocusable(true);
        tile.setContentDescription(title + ", " + summary);
        tile.setOnClickListener(v -> open.run());
        return tile;
    }

    /** Same card palette is carried into each subpage, like RemixerSection. */
    View banner(String title, String summary, int res) {
        LinearLayout outer = new LinearLayout(context);
        outer.setOrientation(LinearLayout.HORIZONTAL);
        outer.setGravity(Gravity.CENTER_VERTICAL);
        outer.setPadding(dp(20), dp(20), dp(20), dp(20));
        outer.setBackground(gradient());
        LinearLayout words = column();
        words.addView(label(title, 24, Color.WHITE, true));
        words.addView(label(summary, 14, 0xffe5e5e5, false));
        outer.addView(words, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        ImageView image = icon(res, 64);
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) image.getLayoutParams();
        lp.setMarginStart(dp(12));
        outer.addView(image, lp);
        return outer;
    }

    void section(LinearLayout parent, String title) {
        TextView header = label(title, 14, accent, true);
        header.setPadding(dp(12), dp(20), dp(12), dp(8));
        parent.addView(header);
    }

    void note(LinearLayout parent, String message) {
        TextView note = label(message, 13, secondary, false);
        note.setPadding(dp(14), dp(8), dp(14), dp(12));
        note.setLineSpacing(dp(2), 1f);
        parent.addView(note);
    }

    LinearLayout row(LinearLayout parent, String title) {
        LinearLayout row = new PreferenceRow(title);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(4);
        parent.addView(row, lp);
        return row;
    }

    /** Labels remain the first child (existing callers may access it). Long choices
     * have a full-width second line, preventing clipped selections at high density. */
    private final class PreferenceRow extends LinearLayout {
        private final TextView titleView;
        PreferenceRow(String title) {
            super(RmControlUi.this.context);
            setOrientation(HORIZONTAL);
            setGravity(Gravity.CENTER_VERTICAL);
            setPadding(dp(16), dp(10), dp(16), dp(10));
            setMinimumHeight(dp(64));
            setBackground(shape(card, 20, 0, 0));
            titleView = label(title, 16, text, false);
            addView(titleView, new LinearLayout.LayoutParams(0,
                    ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        }

        @Override
        public void onViewAdded(View child) {
            super.onViewAdded(child);
            if (child instanceof Spinner) {
                setOrientation(VERTICAL);
                setGravity(Gravity.START);
                titleView.setLayoutParams(new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                lp.topMargin = dp(4);
                child.setLayoutParams(lp);
                child.setContentDescription(titleView.getText());
            } else if (child instanceof Switch) {
                child.setContentDescription(titleView.getText());
                setBackground(pressable(shape(card, 20, 0, 0), 20, alpha(text, 31)));
                setOnClickListener(v -> {
                    if (child.isEnabled()) child.performClick();
                });
            }
        }
    }

    /** Material-style 52dp pill/checked thumb, retaining native checked state,
     * accessibility, enabled state and OnCheckedChangeListener semantics. */
    Switch toggle() {
        Switch sw = new Switch(context);
        StateListDrawable tracks = new StateListDrawable();
        tracks.addState(DISABLED, switchTrack(alpha(text, 31), alpha(text, 31)));
        tracks.addState(CHECKED, switchTrack(accent, accent));
        tracks.addState(DEFAULT, switchTrack(track, outline));

        StateListDrawable thumbs = new StateListDrawable();
        thumbs.addState(new int[]{-android.R.attr.state_enabled, android.R.attr.state_checked},
                shape(alpha(text, 97), 12, 24, 24));
        thumbs.addState(DISABLED,
                new InsetDrawable(shape(alpha(text, 97), 8, 16, 16), dp(4)));
        thumbs.addState(CHECKED, shape(accentInk, 12, 24, 24));
        thumbs.addState(DEFAULT, new InsetDrawable(shape(outline, 8, 16, 16), dp(4)));

        sw.setThumbTintList(null);
        sw.setTrackTintList(null);
        sw.setTrackDrawable(tracks);
        sw.setThumbDrawable(thumbs);
        sw.setSwitchMinWidth(dp(52));
        sw.setSwitchPadding(dp(8));
        sw.setShowText(false);
        sw.setSplitTrack(false);
        sw.setMinHeight(dp(48));
        return sw;
    }

    private GradientDrawable switchTrack(int fill, int stroke) {
        GradientDrawable d = shape(fill, 16, 52, 32);
        d.setStroke(dp(2), stroke);
        d.setPadding(dp(4), dp(4), dp(4), dp(4));
        return d;
    }

    /** Material 3-style thick tonal track and vertical thumb. Native SeekBar keeps
     * the original ranges, callbacks, keyboard/a11y increments and release commits. */
    SeekBar slider() {
        SeekBar seek = new SeekBar(context);
        GradientDrawable base = shape(track, 6, 0, 0);
        GradientDrawable active = shape(accent, 6, 0, 0);
        LayerDrawable progress = new LayerDrawable(new Drawable[]{
                base, new ClipDrawable(active, Gravity.LEFT, ClipDrawable.HORIZONTAL)});
        progress.setId(0, android.R.id.background);
        progress.setId(1, android.R.id.progress);
        for (int i = 0; i < 2; i++) {
            progress.setLayerHeight(i, dp(12));
            progress.setLayerGravity(i, Gravity.CENTER_VERTICAL | Gravity.FILL_HORIZONTAL);
        }
        StateListDrawable thumb = new StateListDrawable();
        thumb.addState(DISABLED, shape(alpha(text, 97), 2, 5, 28));
        thumb.addState(DEFAULT, shape(accent, 2, 5, 28));
        seek.setProgressTintList(null);
        seek.setProgressBackgroundTintList(null);
        seek.setThumbTintList(null);
        seek.setProgressDrawable(progress);
        seek.setThumb(thumb);
        seek.setThumbOffset(dp(3));
        seek.setSplitTrack(false);
        seek.setMinHeight(dp(48));
        seek.setPadding(dp(16), dp(8), dp(16), dp(8));
        return seek;
    }

    /** Remixer's ListPreference opens a themed single-choice dialog. Native
     * dialog-mode Spinner preserves its adapter and selection callbacks. */
    Spinner choice() {
        Spinner sp = new Spinner(context, Spinner.MODE_DIALOG);
        sp.setMinimumHeight(dp(48));
        sp.setBackgroundTintList(ColorStateList.valueOf(accent));
        return sp;
    }

    TextView bodyText() {
        TextView body = label("", 15, text, false);
        body.setLineSpacing(dp(2), 1f);
        body.setPadding(dp(10), dp(4), dp(10), dp(4));
        return body;
    }

    CheckBox checkBox() {
        CheckBox box = new CheckBox(context);
        box.setButtonTintList(new ColorStateList(new int[][]{DISABLED, CHECKED, DEFAULT},
                new int[]{alpha(text, 97), accent, outline}));
        box.setTextColor(text);
        box.setMinHeight(dp(56));
        box.setPadding(dp(8), dp(8), dp(8), dp(8));
        box.setBackground(pressable(shape(card, 16, 0, 0), 16, alpha(text, 31)));
        return box;
    }

    EditText searchField() {
        EditText edit = new EditText(context);
        edit.setTextColor(text);
        edit.setHintTextColor(secondary);
        edit.setTextSize(16);
        edit.setMinHeight(dp(52));
        edit.setPadding(dp(16), dp(10), dp(16), dp(10));
        edit.setBackground(shape(card, 24, 0, 0));
        return edit;
    }

    ListView list() {
        ListView list = new ListView(context);
        list.setDivider(shape(alpha(outline, 40), 0, 0, 0));
        list.setDividerHeight(dp(1));
        list.setPadding(0, dp(4), 0, dp(4));
        list.setClipToPadding(false);
        return list;
    }

    // Native Android dialogs deliberately remain native: RR's framework Dialog.java
    // already runs the user's selected Animation Studio dialog enter/exit effects.
    AlertDialog.Builder dialog() {
        return new AlertDialog.Builder(context) {
            @Override public AlertDialog show() {
                AlertDialog d = super.show();
                for (int which : new int[]{AlertDialog.BUTTON_POSITIVE,
                        AlertDialog.BUTTON_NEGATIVE, AlertDialog.BUTTON_NEUTRAL}) {
                    Button b = d.getButton(which);
                    if (b != null) styleButton(b);
                }
                return d;
            }
        };
    }

    AlertDialog.Builder dialogFromActivity() { return dialog(); }

    Button fullButton() { return button(); }

    Button textButton() {
        Button b = new Button(context, null, android.R.attr.borderlessButtonStyle);
        styleButton(b);
        return b;
    }

    Button button() {
        Button b = new Button(context);
        styleButton(b);
        return b;
    }

    private void styleButton(Button b) {
        b.setAllCaps(false);
        b.setTextColor(new ColorStateList(new int[][]{DISABLED, DEFAULT},
                new int[]{alpha(text, 97), accent}));
        b.setMinHeight(dp(48));
    }
}
