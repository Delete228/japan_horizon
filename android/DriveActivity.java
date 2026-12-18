package org.japanhorizon.engine;

import android.app.NativeActivity;
import android.app.Presentation;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.hardware.display.DisplayManager;
import android.os.Build;
import android.view.Display;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import java.util.ArrayList;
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
        private final float[] data = new float[13];
        // Palette and packed geometry come from panel.rs. Build paths once;
        // a map frame only changes the world-to-screen transform.
        private static final int[] ROAD = {
            0xffb4cce0, 0xffffca62, 0xff44ddda, 0xffbdabf7, 0xff87c995, 0xffd69061, 0xfff09cb5
        };
        private static final String[] AREA = {
            "АВТОДРОМ", "МИЛЯ", "ELECTRIC", "СТАРЫЙ ГОРОД", "ЗАГОРОД", "ГРАВИЙ", "ГОРЫ"
        };
        private static final float START = -310f, FINISH = -1919f;
        private static final class Street {
            final int kind;
            final float width;
            final Path path = new Path();
            Street(int kind, float width) { this.kind = kind; this.width = width; }
        }

        private final Path circuit = new Path(), bridge = new Path(), arrow = new Path();
        private final Path markings = new Path(), grid = new Path();
        private final Path buildings = new Path(), fences = new Path();
        private final ArrayList<Street> streets = new ArrayList<>();
        private float zoom;
        private long previousFrame;

        private void buildMap(float[] points) {
            // Follow both edges around the variable-width skidpad.
            int n = (int) points[0];
            boolean onBridge = false;
            for (int side = 1; side >= -1; side -= 2) {
                for (int j = 0; j <= n; j++) {
                    int i = 1 + 5 * ((side > 0 ? j : n - j) % n);
                    float x = points[i], z = points[i+1];
                    float sx = x + side * points[i+2], sz = z + side * points[i+3];
                    if (side == 1 && j == 0) circuit.moveTo(sx, sz);
                    else circuit.lineTo(sx, sz);
                    if (side < 0 || j == n) continue;
                    if (points[i+4] > 4) {
                        if (!onBridge) bridge.moveTo(x, z);
                        else bridge.lineTo(x, z);
                        onBridge = true;
                    }
                    if (j % 9 == 0) markings.moveTo(x, z);
                    else if (j % 9 <= 4) markings.lineTo(x, z);
                }
            }
            circuit.close();
            for (int i = 1 + 5 * n; i + 5 < points.length; i += 6) {
                int kind = (int) points[i];
                float width = points[i+1];
                if (kind == -1) {
                    // A corner from the facade normal and its perpendicular.
                    // Quarter turns yield the other corners of this footprint.
                    float x = points[i+2], z = points[i+3];
                    float dx = (points[i+4] + points[i+5]) * width * 0.5f;
                    float dz = (points[i+5] - points[i+4]) * width * 0.5f;
                    buildings.moveTo(x + dx, z + dz);
                    buildings.lineTo(x - dz, z + dx);
                    buildings.lineTo(x - dx, z - dz);
                    buildings.lineTo(x + dz, z - dx);
                    buildings.close();
                    continue;
                }
                if (kind == -2) {
                    fences.moveTo(points[i+2], points[i+3]);
                    fences.lineTo(points[i+4], points[i+5]);
                    continue;
                }
                if (kind < 0 || kind >= ROAD.length) continue;
                Street street = null;
                for (Street candidate : streets) {
                    if (candidate.kind == kind && candidate.width == width) street = candidate;
                }
                if (street == null) {
                    street = new Street(kind, width);
                    streets.add(street);
                }
                street.path.moveTo(points[i+2], points[i+3]);
                street.path.lineTo(points[i+4], points[i+5]);
            }
            for (float x = START; x > FINISH; x -= 16) {
                markings.moveTo(x, 0);
                markings.lineTo(x - 7, 0);
            }
            for (int offset = -1000; offset <= 1000; offset += 50) {
                grid.moveTo(offset, -1000); grid.lineTo(offset, 1000);
                grid.moveTo(-1000, offset); grid.lineTo(1000, offset);
            }
        }

        private final char[] digits = new char[16];
        private static final String[] LABELS = {
            "FPS", "КАДР · мс", "ФИЗИКА · Гц", "ШАГ · мс",
            "ВВОД · мс", "ОБ/МИН", "СКОЛЬЖЕНИЕ · °", "РУЛЬ · °"
        };
        private static final int[] INDEX = {3,4,5,6,7,8,10,11};
        private static final int[] PRECISION = {0,1,0,3,1,0,1,1};

        Dashboard(Context context) {
            super(context);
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

        private void stroke(Canvas c, Path path, int color, float width) {
            ink.setStyle(Paint.Style.STROKE);
            ink.setColor(color);
            ink.setStrokeWidth(width);
            c.drawPath(path, ink);
        }

        private void gate(Canvas c, float x, int color, String name) {
            ink.setStrokeWidth(5 / zoom);
            ink.setColor(BG);
            c.drawLine(x, -13, x, 13, ink);
            ink.setStrokeWidth(2.5f / zoom);
            ink.setColor(color);
            c.drawLine(x, -13, x, 13, ink);
            c.save();
            c.translate(x, -13 - 22 / zoom);
            c.rotate((float) Math.toDegrees(data[2]));
            c.scale(1 / zoom, 1 / zoom);
            ink.setStyle(Paint.Style.FILL);
            ink.setColor(BG);
            c.drawRoundRect(-39, -12, 39, 12, 6, 6, ink);
            ink.setTextAlign(Paint.Align.CENTER);
            label(c, name, 0, 6, 16, color);
            ink.setTextAlign(Paint.Align.LEFT);
            c.restore();
        }

        private void drawMap(Canvas c, float bottom) {
            // Show more road at speed. Filter only zoom so even a fast spin
            // or teleport never separates the car marker from its location.
            long now = getDrawingTime();
            float target = (bottom - 96) / (190 + Math.min(300, data[9]) * 1.5f);
            float blend = 1 - (float) Math.exp((previousFrame - now) / 300.0);
            zoom = previousFrame == 0 ? target : zoom + (target - zoom) * blend;
            previousFrame = now;

            ink.setColor(TILE);
            c.drawRoundRect(26, 96, 874, bottom, 18, 18, ink);
            c.save();
            c.clipRect(32, 102, 868, bottom - 6);
            c.translate(450, (96 + bottom) / 2);
            c.save();
            c.rotate(-(float) Math.toDegrees(data[2]));
            c.scale(zoom, zoom);
            c.save();
            c.translate(-data[0] % 50, -data[1] % 50);
            stroke(c, grid, 0xff25384d, 1 / zoom);
            c.restore();
            c.translate(-data[0], -data[1]);

            ink.setStyle(Paint.Style.FILL);
            ink.setColor(0xff32465d);
            c.drawPath(buildings, ink);
            stroke(c, buildings, 0xff65819e, 1.3f / zoom);
            stroke(c, fences, 0xffbc8668, 2 / zoom);
            stroke(c, circuit, BG, 5 / zoom);
            ink.setStyle(Paint.Style.FILL);
            ink.setColor(ROAD[0]);
            c.drawPath(circuit, ink);
            // Draw all borders before the surfaces so intersections stay open.
            ink.setStrokeCap(Paint.Cap.ROUND);
            for (int layer = 0; layer < 2; layer++) {
                for (int i = streets.size() - 1; i >= 0; i--) {
                    Street s = streets.get(i);
                    if (layer == 0) stroke(c, s.path, BG, s.width + 5 / zoom);
                    else stroke(c, s.path, ROAD[s.kind], s.width);
                }
            }
            ink.setStrokeCap(Paint.Cap.BUTT);
            stroke(c, bridge, BG, 16 + 6 / zoom);
            stroke(c, bridge, 0xfff2f9ff, 16);
            stroke(c, markings, 0x88091c32, 1.7f / zoom);
            gate(c, START, MINT, "СТАРТ");
            gate(c, FINISH, ROAD[1], "ФИНИШ");
            c.restore();
            stroke(c, arrow, BG, 8);
            ink.setStyle(Paint.Style.FILL);
            ink.setColor(ORANGE);
            c.drawPath(arrow, ink);
            c.restore();

            float bar = 50 * zoom;
            ink.setColor(BG);
            c.drawRoundRect(44, bottom - 53, 126 + bar, bottom - 16, 10, 10, ink);
            label(c, "50 м", 56, bottom - 28, 18, TEXT);
            ink.setStrokeWidth(3);
            c.drawLine(110, bottom - 34, 110 + bar, bottom - 34, ink);
            c.drawLine(110, bottom - 40, 110, bottom - 29, ink);
            c.drawLine(110 + bar, bottom - 40, 110 + bar, bottom - 29, ink);
        }

        @Override protected void onDraw(Canvas c) {
            if (!isShown() || getWindowVisibility() != VISIBLE) return;
            postInvalidateDelayed(33);
            c.drawColor(BG);
            if (!readPanel(data)) return;
            if (circuit.isEmpty()) {
                float[] points = route();
                if (points == null || points.length < 6) return;
                buildMap(points);
            }
            float scale = Math.min(getWidth() / 900f, getHeight() / 640f);
            float h = Math.min(1060, getHeight() / scale);
            c.save();
            c.translate((getWidth() - 900 * scale) / 2, (getHeight() - h * scale) / 2);
            c.scale(scale, scale);
            ink.setColor(ORANGE);
            c.drawRect(28, 30, 36, 71, ink);
            label(c, "JAPAN HORIZON", 52, 61, 32, TEXT);
            int kind = (int) data[12];
            ink.setColor(ROAD[kind]);
            c.drawCircle(346, 52, 7, ink);
            label(c, AREA[kind], 366, 60, 21, ROAD[kind]);
            ink.setTextAlign(Paint.Align.RIGHT);
            value(c, 9, 0, 793, 70, 59, TEXT);
            label(c, "КМ/Ч", 872, 68, 22, SOFT);
            ink.setTextAlign(Paint.Align.LEFT);
            float bottom = 408 + (h - 640) * 0.42f;
            drawMap(c, bottom);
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
