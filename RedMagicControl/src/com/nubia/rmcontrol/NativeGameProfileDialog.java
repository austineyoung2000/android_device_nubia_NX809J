/* SPDX-License-Identifier: Apache-2.0 */
package com.nubia.rmcontrol;

import android.app.Activity;
import android.view.View;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

/** Settings-side editor for the same profiles used by RR Game Space. No live hardware preview. */
final class NativeGameProfileDialog {
    static void show(Activity a, RmControlUi ui) {
        List<String> pkgs = TriggerProfiles.games(a);
        if (pkgs.isEmpty()) {
            ui.dialogFromActivity().setTitle("Game Space hardware profiles")
                    .setMessage("Add a game in RR Game Space first.").setPositiveButton(android.R.string.ok, null).show();
            return;
        }
        String[] names = new String[pkgs.size()];
        for (int i = 0; i < pkgs.size(); i++) {
            String label = GamePostProcessing.installedLabel(a, pkgs.get(i));
            names[i] = (label == null ? pkgs.get(i) : label)
                    + (NativeGameOptions.customized(NativeGameProfiles.load(a, pkgs.get(i))) ? " · Custom" : "");
        }
        ui.dialogFromActivity().setTitle("Game Space hardware profiles")
                .setItems(names, (d, which) -> edit(a, ui, pkgs.get(which), names[which]))
                .setNegativeButton(android.R.string.cancel, null).show();
    }

    private static void edit(Activity a, RmControlUi ui, String pkg, String title) {
        int[] selections = NativeGameProfiles.load(a, pkg);
        int[] defaults = NativeGameProfiles.defaults(a);
        LinearLayout body = new LinearLayout(a);
        body.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(12 * a.getResources().getDisplayMetrics().density);
        body.setPadding(pad, 0, pad, pad);
        ui.note(body, "Only overridden settings are saved for this game. Native cooling, charge and "
                + "thermal conditions still apply. Hardware returns to device defaults on game exit.");
        for (int i = 0; i < NativeGameOptions.OPTIONS.length; i++) {
            final int index = i;
            NativeGameOptions.Option o = NativeGameOptions.OPTIONS[i];
            if (o.zone != 0) {
                ui.section(body, o.label);
                final int count = NativeLedPalette.count(o.zone);
                int[] current = {selections[i] < 0 ? defaults[i] : selections[i]};
                LinearLayout row = ui.row(body, "Lighting effect");
                Spinner effects = ui.choice();
                effects.setAdapter(new ArrayAdapter<>(a, R.layout.rm_ui_choice_item, NativeLedPalette.EFFECTS));
                effects.setSelection(current[0] / count);
                row.addView(effects);
                Button inherit = ui.button();
                inherit.setText(selections[i] < 0 ? "Using device default" : "Use device default");
                NativeColorSwatches colors = new NativeColorSwatches(a, ui, o.zone, current[0] % count, value -> {
                    current[0] = current[0] / count * count + value;
                    selections[index] = current[0];
                    inherit.setText("Use device default");
                });
                body.addView(colors);
                inherit.setOnClickListener(v -> {
                    selections[index] = NativeGameOptions.INHERIT;
                    current[0] = defaults[index];
                    effects.setSelection(current[0] / count);
                    colors.setSelection(current[0] % count);
                    inherit.setText("Using device default");
                });
                effects.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                    @Override public void onItemSelected(AdapterView<?> p, View v, int position, long id) {
                        int next = position * count + current[0] % count;
                        if (next == current[0]) return;
                        current[0] = next;
                        selections[index] = next;
                        inherit.setText("Use device default");
                    }
                    @Override public void onNothingSelected(AdapterView<?> p) {}
                });
                body.addView(inherit);
                continue;
            }
            ArrayList<String> labels = new ArrayList<>();
            ArrayList<Integer> values = new ArrayList<>();
            labels.add("Use device default"); values.add(NativeGameOptions.INHERIT);
            if ("haptic".equals(o.kind)) {
                labels.add("Off"); values.add(0);
                for (int ms = 5; ms <= 60; ms++) { labels.add(ms + " ms"); values.add(ms); }
            } else {
                for (int j = 0; j < o.names.length; j++) { labels.add(o.names[j]); values.add(j); }
            }
            LinearLayout row = ui.row(body, o.label);
            Spinner spinner = ui.choice();
            spinner.setAdapter(new ArrayAdapter<>(a, R.layout.rm_ui_choice_item, labels));
            spinner.setSelection(Math.max(0, values.indexOf(selections[i])));
            spinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                @Override public void onItemSelected(AdapterView<?> p, View v, int position, long id) {
                    selections[index] = values.get(position);
                }
                @Override public void onNothingSelected(AdapterView<?> p) {}
            });
            row.addView(spinner);
            if (!o.hint.isEmpty()) ui.note(body, o.hint);
        }
        ScrollView scroll = new ScrollView(a);
        scroll.addView(body);
        ui.dialogFromActivity().setTitle(title).setView(scroll)
                .setPositiveButton("Save", (d, w) -> saved(a, NativeGameProfiles.save(a, pkg, selections)))
                .setNeutralButton("Reset", (d, w) -> saved(a,
                        NativeGameProfiles.save(a, pkg, NativeGameOptions.inherited())))
                .setNegativeButton(android.R.string.cancel, null).show();
    }

    private static void saved(Activity a, boolean ok) {
        Toast.makeText(a, ok ? "Game profile saved" : "Could not save game profile", Toast.LENGTH_SHORT).show();
    }
    private NativeGameProfileDialog() {}
}
