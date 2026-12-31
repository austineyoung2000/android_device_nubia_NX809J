/* SPDX-License-Identifier: Apache-2.0 */
package com.nubia.rmcontrol;

import android.content.Context;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.function.IntConsumer;

/** RR theme accent selects the physical color bubbles; RGB animation presets retain their IDs. */
final class NativeColorSwatches extends LinearLayout {
    private final RmControlUi ui;
    private final int zone;
    private final IntConsumer onSelection;
    private final TextView[] buttons;
    private final TextView summary;
    private final String[] names;
    private int selection;
    NativeColorSwatches(Context c, RmControlUi ui, int zone, int selected, IntConsumer onSelection) {
        super(c);
        this.ui = ui; this.zone = zone; this.onSelection = onSelection;
        names = NativeLedPalette.names(zone);
        buttons = new TextView[names.length];
        setOrientation(VERTICAL);
        setPadding(dp(8), dp(4), dp(8), dp(8));
        summary = ui.bodyText();
        addView(summary);
        for (int i = 0; i < names.length; i += 4) {
            LinearLayout row = new LinearLayout(c);
            row.setGravity(Gravity.CENTER);
            addView(row, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT));
            for (int j = i; j < Math.min(i + 4, names.length); j++) {
                final int index = j;
                TextView b = new TextView(c);
                b.setGravity(Gravity.CENTER);
                b.setTextColor(Color.WHITE);
                b.setTextSize(15);
                b.setShadowLayer(2f, 0f, 1f, Color.BLACK);
                b.setContentDescription(names[j]);
                b.setFocusable(true);
                b.setOnClickListener(v -> {
                    setSelection(index);
                    onSelection.accept(index);
                });
                LayoutParams lp = new LayoutParams(dp(48), dp(48));
                lp.setMargins(dp(6), dp(5), dp(6), dp(5));
                row.addView(b, lp);
                buttons[j] = b;
            }
        }
        setSelection(selected);
    }

    void setSelection(int selected) {
        selection = selected >= 0 && selected < buttons.length ? selected : 0;
        summary.setText("Lighting color · " + names[selection]);
        int[] colors = NativeLedPalette.colors();
        for (int i = 0; i < buttons.length; i++) {
            GradientDrawable bubble = i < colors.length ? new GradientDrawable()
                    : new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                            new int[]{0xffff0000, 0xffffff00, 0xff00ff00, 0xff00ffff, 0xff0000ff, 0xffff00ff});
            if (i < colors.length) bubble.setColor(colors[i]);
            bubble.setShape(GradientDrawable.OVAL);
            bubble.setStroke(dp(i == selection ? 3 : 1), i == selection ? ui.accent : ui.outline);
            TextView b = buttons[i];
            b.setBackground(ui.pressable(bubble, 24, 0x40ffffff));
            b.setText(i >= colors.length ? (i == selection ? "✓ " : "") + (i - 7)
                    : i == selection ? "✓" : "");
            b.setSelected(i == selection);
        }
    }
    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }
}
