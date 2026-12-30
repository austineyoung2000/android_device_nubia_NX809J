/*
 * SPDX-FileCopyrightText: The Resurrected Remix Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Presentation only. Keep the hub unchanged; subpages use RR's SettingsLib
 * expressive Material widgets and preference-group styling.
 */
package com.nubia.rmcontrol;

import android.app.AlertDialog;
import android.content.Context;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.ContextThemeWrapper;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ListView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.Spinner;
import android.widget.SpinnerAdapter;
import android.widget.ArrayAdapter;
import android.widget.TextView;

import com.google.android.material.materialswitch.MaterialSwitch;
import com.google.android.material.slider.LabelFormatter;
import com.google.android.material.slider.Slider;
import com.android.settingslib.widget.theme.R;
import java.util.function.IntConsumer;
import java.util.function.IntFunction;
import java.util.function.IntUnaryOperator;

final class RmControlUi {
    private static final int[] CHECKED = {android.R.attr.state_checked};
    private static final int[] DISABLED = {-android.R.attr.state_enabled};
    private static final int[] DEFAULT = {};
    final Context context;
    private final Context preferenceContext;
    final int pageSurface, preferenceCard;
    final boolean night;
    final int accent, surface, card, text, secondary, outline, accentInk, track;
    private final int cardTop, cardBottom, cardMark;

    RmControlUi(Context context) {
        this.context = context;
        preferenceContext = new ContextThemeWrapper(context, R.style.Theme_SubSettingsBase_Expressive);
        pageSurface = preferenceContext.getColor(R.color.settingslib_materialColorSurfaceContainer);
        preferenceCard = preferenceContext.getColor(R.color.settingslib_materialColorSurfaceBright);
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
                && pageSurface == other.pageSurface && preferenceCard == other.preferenceCard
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

    /** Only the subpages contain preference rows. No reparenting or listener rebinding. */
    LinearLayout pageColumn() {
        LinearLayout page = new LinearLayout(context) {
            @Override protected void onMeasure(int widthSpec, int heightSpec) {
                groupRows(this);
                super.onMeasure(widthSpec, heightSpec);
            }
        };
        page.setOrientation(LinearLayout.VERTICAL);
        return page;
    }

    private TextView preferenceText(CharSequence value, boolean title) {
        TextView t = new TextView(preferenceContext);
        t.setTextAppearance(title ? R.style.TextAppearance_SettingsLib_PreferenceTitle
                : R.style.TextAppearance_SettingsLib_PreferenceSummary);
        t.setText(value);
        return t;
    }

    private void groupRows(LinearLayout parent) {
        if (parent.getOrientation() != LinearLayout.VERTICAL) return;
        GroupRow preceding = null;
        boolean first = true;
        for (int i = 0; i < parent.getChildCount(); i++) {
            View child = parent.getChildAt(i);
            if (child.getVisibility() == View.GONE) continue;
            if (child instanceof GroupRow) {
                GroupRow row = (GroupRow) child;
                if (preceding != null) {
                    preceding.setGroupShape(first, false);
                    first = false;
                }
                preceding = row;
            } else {
                if (preceding != null) preceding.setGroupShape(first, true);
                preceding = null;
                first = true;
                if (child instanceof LinearLayout) groupRows((LinearLayout) child);
            }
        }
        if (preceding != null) preceding.setGroupShape(first, true);
    }

    /** RR SettingsPreferenceGroupAdapter uses 20dp outside / 4dp inside radii,
     * SurfaceBright, and adjacent rows. Its drawable also insets the card by
     * 16dp; our page already has that inset, so apply the same shape directly. */
    private class GroupRow extends LinearLayout {
        private int groupState = -1;
        GroupRow() {
            super(RmControlUi.this.preferenceContext);
            setPadding(dp(16), dp(16), dp(16), dp(16));
            setMinimumHeight(dp(72));
            setClipToPadding(false);
            setGroupShape(true, true);
        }
        void setGroupShape(boolean first, boolean last) {
            int state = (first ? 1 : 0) | (last ? 2 : 0);
            if (groupState == state) return;
            groupState = state;
            float outer = getResources().getDimensionPixelSize(R.dimen.settingslib_preference_corner_radius);
            float top = first ? outer : dp(4);
            float bottom = last ? outer : dp(4);
            GradientDrawable fill = new GradientDrawable();
            fill.setColor(preferenceCard);
            fill.setCornerRadii(new float[]{top,top,top,top,bottom,bottom,bottom,bottom});
            GradientDrawable mask = new GradientDrawable();
            mask.setColor(Color.WHITE);
            mask.setCornerRadii(new float[]{top,top,top,top,bottom,bottom,bottom,bottom});
            setBackground(new RippleDrawable(ColorStateList.valueOf(alpha(text, 31)), fill, mask));
            setPadding(dp(16), dp(16), dp(16), dp(16));
        }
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

    void hubSection(LinearLayout parent, String title) {
        TextView header = label(title, 14, accent, true);
        header.setPadding(dp(12), dp(20), dp(12), dp(8));
        parent.addView(header);
    }

    void section(LinearLayout parent, String title) {
        TextView header = new TextView(preferenceContext);
        header.setTextAppearance(R.style.TextAppearance_CategoryTitle_SettingsLib);
        header.setTextColor(preferenceContext.getColor(R.color.settingslib_materialColorPrimary));
        header.setText(title);
        header.setPadding(dp(8), dp(28), dp(8), dp(10));
        parent.addView(header);
    }

    void note(LinearLayout parent, String message) {
        TextView note = preferenceText(message, false);
        note.setPadding(dp(14), dp(8), dp(14), dp(12));
        note.setLineSpacing(dp(2), 1f);
        parent.addView(note);
    }

    LinearLayout row(LinearLayout parent, String title) {
        LinearLayout row = new PreferenceRow(title);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(2);
        parent.addView(row, lp);
        return row;
    }

    /** Labels remain the first child (existing callers may access it). Long choices
     * have a full-width second line, preventing clipped selections at high density. */
    private final class PreferenceRow extends GroupRow {
        private final TextView titleView;
        PreferenceRow(String title) {
            setOrientation(HORIZONTAL);
            setGravity(Gravity.CENTER_VERTICAL);
            titleView = preferenceText(title, true);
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
                child.setLayoutParams(new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
                child.setContentDescription(titleView.getText());
                ((Spinner) child).setPrompt(titleView.getText());
                setOnClickListener(v -> {
                    if (child.isEnabled()) child.performClick();
                });
            } else if (child instanceof MaterialSwitch || child instanceof Button) {
                if (child instanceof MaterialSwitch) child.setContentDescription(titleView.getText());
                setOnClickListener(v -> {
                    if (child.isEnabled()) child.performClick();
                });
            }
        }
    }

    /** Inflate the exact switch used by RR's expressive SwitchPreferenceCompat:
     * MaterialSwitch, SettingsLib track/outline/checked and cross icons, dynamic colors. */
    MaterialSwitch toggle() {
        MaterialSwitch sw = (MaterialSwitch) LayoutInflater.from(preferenceContext).inflate(
                R.layout.settingslib_expressive_preference_switch, null);
        sw.setId(View.NO_ID);
        // The stock preference's row owns clicks; our retained hardware callbacks
        // also need the actual switch to remain directly operable.
        sw.setClickable(true);
        sw.setFocusable(true);
        return sw;
    }

    /** Inflate the same slider frame and dimensions as SettingsLib SliderPreference.
     * Hardware properties are NOT Settings.System preference keys: display values
     * live, commit through the existing callback on release (or keyboard/a11y). */
    void slider(LinearLayout parent, String title, int max, int initial,
            IntUnaryOperator normalize, IntFunction<String> format, IntConsumer commit) {
        GroupRow row = new GroupRow();
        row.setOrientation(LinearLayout.VERTICAL);
        row.addView(preferenceText(title, true));
        TextView summary = preferenceText(format.apply(normalize.applyAsInt(initial)), false);
        row.addView(summary);
        View frame = LayoutInflater.from(preferenceContext).inflate(
                com.android.settingslib.widget.preference.slider.R.layout.settingslib_expressive_layout_slider,
                row, false);
        Slider bar = frame.findViewById(com.android.settingslib.widget.preference.slider.R.id.slider);
        bar.setId(View.NO_ID);
        bar.setValueFrom(0);
        bar.setValueTo(max);
        bar.setStepSize(1);
        bar.setValue(initial);
        bar.setLabelBehavior(LabelFormatter.LABEL_FLOATING);
        bar.setLabelFormatter(v -> format.apply(normalize.applyAsInt(Math.round(v))));
        bar.setContentDescription(title);
        bar.setTrackHeight(sliderDim(com.android.settingslib.widget.preference.slider.R.dimen.settingslib_expressive_slider_track_height));
        bar.setTrackInsideCornerSize(sliderDim(com.android.settingslib.widget.preference.slider.R.dimen.settingslib_expressive_slider_track_inside_corner_size));
        bar.setTrackStopIndicatorSize(sliderDim(com.android.settingslib.widget.preference.slider.R.dimen.settingslib_expressive_slider_track_stop_indicator_size));
        bar.setThumbWidth(sliderDim(com.android.settingslib.widget.preference.slider.R.dimen.settingslib_expressive_slider_thumb_width));
        bar.setThumbHeight(sliderDim(com.android.settingslib.widget.preference.slider.R.dimen.settingslib_expressive_slider_thumb_height));
        bar.setThumbElevation(sliderDim(com.android.settingslib.widget.preference.slider.R.dimen.settingslib_expressive_slider_thumb_elevation));
        bar.setThumbStrokeWidth(sliderDim(com.android.settingslib.widget.preference.slider.R.dimen.settingslib_expressive_slider_thumb_stroke_width));
        bar.setThumbTrackGapSize(sliderDim(com.android.settingslib.widget.preference.slider.R.dimen.settingslib_expressive_slider_thumb_track_gap_size));
        int tick = sliderDim(com.android.settingslib.widget.preference.slider.R.dimen.settingslib_expressive_slider_tick_radius);
        bar.setTickActiveRadius(tick);
        bar.setTickInactiveRadius(tick);
        bar.setTickVisible(false);
        final boolean[] tracking = {false};
        final IntConsumer finish = value -> {
            final int corrected = normalize.applyAsInt(value);
            if (corrected != value) bar.setValue(corrected);
            commit.accept(corrected);
        };
        bar.addOnSliderTouchListener(new Slider.OnSliderTouchListener() {
            @Override public void onStartTrackingTouch(Slider s) { tracking[0] = true; }
            @Override public void onStopTrackingTouch(Slider s) {
                tracking[0] = false;
                finish.accept(Math.round(s.getValue()));
            }
        });
        bar.addOnChangeListener((s, value, fromUser) -> {
            summary.setText(format.apply(normalize.applyAsInt(Math.round(value))));
            if (fromUser && !tracking[0]) finish.accept(Math.round(value));
        });
        row.addView(frame);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(2);
        parent.addView(row, lp);
    }

    private int sliderDim(int resource) {
        return context.getResources().getDimensionPixelSize(resource);
    }

    /** Summary-only, full-row ListPreference-style single-choice dialog.
     * Keep the actual Spinner and its existing selection/adapter callbacks. */
    Spinner choice() {
        Spinner sp = new Spinner(preferenceContext, Spinner.MODE_DIALOG) {
            @Override public void setAdapter(SpinnerAdapter adapter) {
                if (adapter instanceof ArrayAdapter) {
                    ((ArrayAdapter<?>) adapter).setDropDownViewResource(
                            com.nubia.rmcontrol.R.layout.rm_ui_choice_dialog_item);
                }
                super.setAdapter(adapter);
            }
        };
        sp.setBackground(null);
        sp.setPadding(0, 0, 0, 0);
        sp.setMinimumHeight(0);
        return sp;
    }

    TextView bodyText() {
        TextView body = preferenceText("", false);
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
        return new AlertDialog.Builder(preferenceContext);
    }

    AlertDialog.Builder dialogFromActivity() { return dialog(); }

    Button fullButton() { return button(); }

    Button textButton() {
        Button b = new Button(preferenceContext, null, 0,
                R.style.Widget_SettingsLib_DialogButton);
        styleButton(b);
        return b;
    }

    Button button() {
        Button b = new Button(preferenceContext, null, 0,
                R.style.Widget_SettingsLib_DialogButton_Outline);
        styleButton(b);
        b.setStateListAnimator(null);
        return b;
    }

    private void styleButton(Button b) {
        b.setAllCaps(false);
        b.setTextColor(new ColorStateList(new int[][]{DISABLED, DEFAULT},
                new int[]{alpha(text, 97), accent}));
        b.setMinHeight(dp(48));
        b.setMinimumWidth(0);
    }
}
