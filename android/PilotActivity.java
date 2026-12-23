// SPDX-License-Identifier: GPL-3.0-only
package org.japanhorizon.engine;

import android.app.Activity;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.os.Bundle;
import android.text.SpannableString;
import android.text.style.RelativeSizeSpan;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Route picker for the separate Kanto pilot APK. Each drive gets a new native session. */
public final class PilotActivity extends Activity {
    private static final int BG = 0xff090f19, TILE = 0xff192b42, TEXT = 0xfff3f7fc;
    private static final int MINT = 0xff54ead0, ORANGE = 0xffff794f;
    private static final int[][] STATES = {
        {android.R.attr.state_pressed}, {android.R.attr.state_selected}, {}
    };

    private final Button[] choices = new Button[5];
    private int current;
    private boolean opening, hatHeld;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        ScrollView screen = new ScrollView(this);
        screen.setBackgroundColor(BG);
        screen.setFillViewport(true);
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setGravity(Gravity.CENTER);
        int gutter = getResources().getDisplayMetrics().widthPixels / 9;
        list.setPadding(gutter, dp(14), gutter, dp(14));
        screen.addView(list);
        list.addView(label("JAPAN HORIZON   /   KANTO PILOT", 18, MINT));
        route(list, 0, "akihabara", "Akihabara", "667 m    ·    Electric Town and the station lane");
        route(list, 1, "haruna-a", "Haruna A", "6.73 km    ·    Three evenly matched hairpins");
        route(list, 2, "haruna-b", "Haruna B", "6.73 km    ·    A tighter second hairpin");
        route(list, 3, "haruna-b2", "Haruna B2", "6.20 km    ·    Shorter descent with variable shoulders");
        route(list, 4, "haruna-b2-wide", "Haruna B2 Wide", "6.20 km    ·    4.4 m lanes and the Takane pullout");
        list.addView(label("D-pad  Choose     ·     A  Drive     ·     Tap a route", 14, TEXT));
        setContentView(screen);
        choose(saved == null ? 0 : saved.getInt("route"));
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private TextView label(String text, int size, int color) {
        TextView label = new TextView(this);
        label.setText(text);
        label.setTextSize(size);
        label.setTypeface(Typeface.DEFAULT_BOLD);
        label.setTextColor(color);
        label.setGravity(Gravity.CENTER);
        label.setPadding(0, dp(8), 0, dp(8));
        return label;
    }

    private void route(LinearLayout list, final int index, final String id, String name, String note) {
        Button button = new Button(this);
        choices[index] = button;
        SpannableString text = new SpannableString(name + "\n" + note);
        text.setSpan(new RelativeSizeSpan(0.68f), name.length() + 1, text.length(), 0);
        button.setAllCaps(false);
        button.setText(text);
        button.setTextSize(21);
        button.setTypeface(Typeface.DEFAULT_BOLD);
        button.setMinimumHeight(dp(72));
        button.setBackgroundTintList(new ColorStateList(STATES, new int[] {ORANGE, MINT, TILE}));
        button.setTextColor(new ColorStateList(STATES, new int[] {BG, BG, TEXT}));
        button.setOnFocusChangeListener(new View.OnFocusChangeListener() {
            @Override public void onFocusChange(View view, boolean focused) {
                if (focused) select(index);
            }
        });
        button.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View view) {
                if (opening) return;
                opening = true;
                select(index);
                startActivity(new Intent(PilotActivity.this, DriveActivity.class).putExtra("pilot", id));
            }
        });
        list.addView(button, LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
    }

    @Override protected void onResume() {
        super.onResume();
        opening = false;
        hatHeld = false;
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        out.putInt("route", current);
        super.onSaveInstanceState(out);
    }

    private void select(int index) {
        current = index;
        for (int i = 0; i < choices.length; ++i) choices[i].setSelected(i == index);
    }

    private void choose(int index) {
        select(Math.floorMod(index, choices.length));
        Button button = choices[current];
        // The fifth choice can be below the fold. A joystick hat may
        // leave Android in touch mode, where requestFocus() can fail.
        if (!button.requestFocus()) {
            button.requestRectangleOnScreen(new Rect(0, 0, button.getWidth(), button.getHeight()));
        }
    }

    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        int key = e.getKeyCode();
        boolean first = e.getAction() == KeyEvent.ACTION_DOWN && e.getRepeatCount() == 0;
        switch (key) {
            case KeyEvent.KEYCODE_DPAD_UP:
            case KeyEvent.KEYCODE_DPAD_LEFT:
                if (first) choose(current - 1);
                return true;
            case KeyEvent.KEYCODE_DPAD_DOWN:
            case KeyEvent.KEYCODE_DPAD_RIGHT:
                if (first) choose(current + 1);
                return true;
            case KeyEvent.KEYCODE_BUTTON_A:
            case KeyEvent.KEYCODE_DPAD_CENTER:
            case KeyEvent.KEYCODE_ENTER:
                if (first) choices[current].performClick();
                return true;
            default:
                return super.dispatchKeyEvent(e);
        }
    }

    // Some handhelds deliver the D-pad as a joystick hat instead of key events.
    @Override public boolean onGenericMotionEvent(MotionEvent e) {
        if (e.getAction() == MotionEvent.ACTION_MOVE) {
            float axis = e.getAxisValue(MotionEvent.AXIS_HAT_Y);
            if (axis == 0) axis = e.getAxisValue(MotionEvent.AXIS_HAT_X);
            boolean down = Math.abs(axis) > 0.5f;
            if (down && !hatHeld) choose(current + (axis > 0 ? 1 : -1));
            hatHeld = down;
            return true;
        }
        return super.onGenericMotionEvent(e);
    }
}
