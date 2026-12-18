package org.japanhorizon.engine;

import android.app.NativeActivity;
import android.app.Presentation;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.hardware.display.DisplayManager;
import android.os.Build;
import android.view.Display;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@SuppressWarnings("deprecation")
public final class DriveActivity extends NativeActivity implements DisplayManager.DisplayListener {
    static { System.loadLibrary("jh_client"); }
    private static native float[] route();
    private static native boolean readPanel(float[] out);

    private DisplayManager manager;
    private Presentation panel;
    // Display.getType() is not in the public SDK. Restrict the fallback to
    // positively identified internal panels, never the first presentation.
    private static final Pattern TYPE = Pattern.compile("\\btype[ =]+([A-Z_]+)\\b");

    private static boolean internal(Display display) {
        String description = display.toString();
        if (description.contains("virtual:") || description.contains("overlay:")) return false;
        Matcher type = TYPE.matcher(description);
        if (type.find()) {
            String name = type.group(1);
            return name.equals("INTERNAL") || name.equals("BUILT_IN");
        }
        String model = Build.MODEL.toLowerCase(Locale.ROOT);
        String name = display.getName().toLowerCase(Locale.ROOT);
        return (model.startsWith("ayn thor") || model.startsWith("retroid pocket duo"))
                && (name.equals("screen-2") || name.equals("built-in screen"))
                && (display.getFlags() & Display.FLAG_SECURE) != 0;
    }

    @Override protected void onResume() {
        super.onResume();
        manager = getSystemService(DisplayManager.class);
        if (manager != null) {
            manager.registerDisplayListener(this, null);
            refresh();
        }
    }

    @Override protected void onPause() {
        if (manager != null) manager.unregisterDisplayListener(this);
        manager = null;
        closePanel();
        super.onPause();
    }

    @Override public void onDisplayAdded(int id) { refresh(); }
    @Override public void onDisplayRemoved(int id) { refresh(); }
    @Override public void onDisplayChanged(int id) { refresh(); }

    private void closePanel() {
        if (panel != null) panel.dismiss();
        panel = null;
    }

    private void refresh() {
        if (manager == null) return;
        Display target = null;
        int main = getWindowManager().getDefaultDisplay().getDisplayId();
        for (Display d : manager.getDisplays(DisplayManager.DISPLAY_CATEGORY_PRESENTATION)) {
            if (d.getDisplayId() != main && d.getDisplayId() != Display.DEFAULT_DISPLAY
                    && d.isValid() && d.getState() == Display.STATE_ON && internal(d)) {
                target = d;
                break;
            }
        }
        if (panel != null && panel.isShowing() && target != null
                && panel.getDisplay().getDisplayId() == target.getDisplayId()) return;
        closePanel();
        if (target == null) return;
        try {
            Presentation p = new Presentation(this, target, android.R.style.Theme_Material_NoActionBar_Fullscreen);
            Window w = p.getWindow();
            if (w == null) return;
            w.addFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                    | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE);
            w.getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
            p.setContentView(new Dashboard(p.getContext()));
            p.show();
            panel = p;
        } catch (WindowManager.InvalidDisplayException | WindowManager.BadTokenException
                | SecurityException e) {
            android.util.Log.w("JapanHorizon", "Secondary display unavailable", e);
        }
    }

    private static final class Dashboard extends View {
        private static final int BG = 0xff090f19, TILE = 0xff131f30, TEXT = 0xfff3f7fc;
        private static final int SOFT = 0xffa4b8cf, MINT = 0xff54ead0, ORANGE = 0xffff794f;
        private final Paint ink = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final float[] data = new float[12];
        private final Path track = new Path(), arrow = new Path();
        private final RectF bounds = new RectF();
        private final char[] digits = new char[16];
        private static final String[] LABELS = {
            "FPS", "КАДР · мс", "ФИЗИКА · Гц", "ШАГ · мс",
            "ВВОД · мс", "ОБ/МИН", "СКОЛЬЖЕНИЕ · °", "РУЛЬ · °"
        };
        private static final int[] INDEX = {3,4,5,6,7,8,10,11};
        private static final int[] PRECISION = {0,1,0,3,1,0,1,1};

        Dashboard(Context context) {
            super(context);
            float[] points = route();
            if (points != null && points.length >= 4) {
                track.moveTo(points[0], points[1]);
                for (int i = 2; i + 1 < points.length; i += 2) track.lineTo(points[i], points[i+1]);
                track.close();
                track.computeBounds(bounds, true);
            }
            arrow.moveTo(0, -18);
            arrow.lineTo(13, 14);
            arrow.lineTo(0, 9);
            arrow.lineTo(-13, 14);
            arrow.close();
            ink.setTypeface(Typeface.DEFAULT_BOLD);
            ink.setStrokeJoin(Paint.Join.ROUND);
        }

        private void label(Canvas c, String text, float x, float y, int size, int color) {
            ink.setColor(color);
            ink.setTextSize(size);
            c.drawText(text, x, y, ink);
        }

        private void value(Canvas c, int index, int precision, float x, float y, int size, int color) {
            float v = data[index];
            if (!Float.isFinite(v) || (v < 0 && index >= 4 && index <= 7)) {
                label(c, "—", x, y, size, SOFT);
                return;
            }
            int n = Math.round(Math.abs(v) * (precision == 3 ? 1000 : precision == 1 ? 10 : 1));
            int pos = digits.length;
            for (int i = 0; i < precision; i++, n /= 10) digits[--pos] = (char) ('0' + n % 10);
            if (precision > 0) digits[--pos] = '.';
            do { digits[--pos] = (char) ('0' + n % 10); } while ((n /= 10) > 0);
            if (v < 0) digits[--pos] = '−';
            ink.setColor(color);
            ink.setTextSize(size);
            c.drawText(digits, pos, digits.length - pos, x, y, ink);
        }

        @Override protected void onDraw(Canvas c) {
            if (!isShown() || getWindowVisibility() != VISIBLE) return;
            postInvalidateDelayed(33);
            c.drawColor(BG);
            if (bounds.isEmpty() || !readPanel(data)) return;
            float scale = Math.min(getWidth() / 900f, getHeight() / 640f);
            float h = Math.min(1060, getHeight() / scale);
            c.save();
            c.translate((getWidth() - 900 * scale) / 2, (getHeight() - h * scale) / 2);
            c.scale(scale, scale);
            ink.setColor(ORANGE);
            c.drawRect(28, 30, 36, 71, ink);
            label(c, "JAPAN HORIZON", 52, 61, 32, TEXT);
            label(c, "ТЕЛЕМЕТРИЯ", 336, 60, 21, MINT);
            ink.setTextAlign(Paint.Align.RIGHT);
            value(c, 9, 0, 793, 70, 59, TEXT);
            label(c, "КМ/Ч", 872, 68, 22, SOFT);
            ink.setTextAlign(Paint.Align.LEFT);
            float bottom = 408 + (h - 640) * 0.42f;
            ink.setColor(TILE);
            c.drawRoundRect(26, 96, 874, bottom, 18, 18, ink);
            ink.setColor(0xff213147);
            ink.setStrokeWidth(1);
            for (int i = 70; i <= 830; i += 38) c.drawLine(i, 112, i, bottom - 16, ink);
            for (int j = 138; j < bottom - 20; j += 38) c.drawLine(44, j, 856, j, ink);
            float zoom = Math.min(690 / bounds.width(), (bottom - 164) / bounds.height());
            c.save();
            c.translate(450, (96 + bottom) / 2);
            c.scale(zoom, zoom);
            c.translate(-bounds.centerX(), -bounds.centerY());
            ink.setStyle(Paint.Style.STROKE);
            ink.setColor(BG); ink.setStrokeWidth(19 / zoom); c.drawPath(track, ink);
            ink.setColor(0xffbad4ec); ink.setStrokeWidth(10 / zoom); c.drawPath(track, ink);
            c.translate(data[0], data[1]);
            c.scale(1 / zoom, 1 / zoom);
            c.rotate((float) Math.toDegrees(data[2]));
            ink.setColor(BG); ink.setStrokeWidth(7); c.drawPath(arrow, ink);
            ink.setStyle(Paint.Style.FILL);
            ink.setColor(ORANGE); c.drawPath(arrow, ink);
            c.restore();
            float row = (h - bottom - 30) / 2;
            for (int i = 0; i < LABELS.length; i++) {
                float x = 26 + (i % 4) * 215, y = bottom + 14 + (i / 4) * row;
                ink.setColor(TILE);
                c.drawRoundRect(x, y, x + 203, y + row - 10, 12, 12, ink);
                label(c, LABELS[i], x + 14, y + row * 0.30f, 18, SOFT);
                value(c, INDEX[i], PRECISION[i], x + 14, y + row * 0.76f,
                        row > 130 ? 48 : 38, i == 0 || i == 2 ? MINT : TEXT);
            }
            c.restore();
        }
    }
}
