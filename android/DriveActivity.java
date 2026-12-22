package org.japanhorizon.engine;

import android.app.NativeActivity;
import android.app.Presentation;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.hardware.display.DisplayManager;
import android.os.Build;
import android.view.Display;
import android.view.MotionEvent;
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
    private static native float[] route(int revision);
    private static native boolean readPanel(float[] out, int displayed);
    private static native void menuTap(int row, int delta, int revision);

    private DisplayManager manager;
    private Presentation panel;
    private int frameLimit;

    // Called by android_main on a preference change, even on single-screen devices.
    public void setFrameLimit(final int fps) {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                frameLimit = fps;
                if (manager != null) applyRefreshRate(frameLimit);
            }
        });
    }

    private void applyRefreshRate(int fps) {
        Window window = getWindow();
        WindowManager.LayoutParams params = window.getAttributes();
        int modeId = 0;
        float preferred = 0;
        if (fps > 0) {
            Display display = getWindowManager().getDefaultDisplay();
            Display.Mode current = display.getMode();
            // Never change resolution. Allow fractional rates such as 119.88 Hz.
            float best = Float.POSITIVE_INFINITY;
            for (Display.Mode mode : display.getSupportedModes()) {
                if (mode.getPhysicalWidth() != current.getPhysicalWidth()
                        || mode.getPhysicalHeight() != current.getPhysicalHeight()) continue;
                float hz = mode.getRefreshRate();
                if (Math.abs(hz - fps) < 0.5f) {
                    modeId = mode.getModeId();
                    break;
                }
                // Older systems need a real mode. Keep pacing at the requested
                // cap even when the panel only offers a faster rate.
                if (Build.VERSION.SDK_INT < 34 && hz > fps && hz < best) {
                    best = hz;
                    modeId = mode.getModeId();
                }
            }
            // Android 14 can accept a content rate with no exact display mode.
            if (modeId == 0 && Build.VERSION.SDK_INT >= 34) preferred = fps;
        }
        if (params.preferredDisplayModeId == modeId && params.preferredRefreshRate == preferred) return;
        params.preferredDisplayModeId = modeId;
        params.preferredRefreshRate = preferred;
        window.setAttributes(params);
    }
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
            applyRefreshRate(frameLimit);
            refresh();
        }
    }

    @Override protected void onPause() {
        if (manager != null) manager.unregisterDisplayListener(this);
        manager = null;
        applyRefreshRate(0);
        closePanel();
        super.onPause();
    }

    @Override public void onDisplayAdded(int id) { refresh(); }
    @Override public void onDisplayRemoved(int id) { refresh(); }
    @Override public void onDisplayChanged(int id) {
        if (manager != null && id == getWindowManager().getDefaultDisplay().getDisplayId()) {
            applyRefreshRate(frameLimit);
        }
        refresh();
    }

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
            // Keep gamepad focus on NativeActivity. Only the pause menu
            // accepts touch events on this display.
            w.addFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE);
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
        private static final int DISTANCE = 24, PIN_X = 25, PIN_Z = 26, SAMPLES = 27;
        private static final int HEADER = 28, LOOKAHEAD = 256, ROUTE = 0xffccff3f;
        private final float[] data = new float[HEADER + 2 * LOOKAHEAD];
        private final Path navigation = new Path();
        // Same layout as panel.rs. MENU = 0 shows the map, 1..9 selects a row.
        private static final int MENU = 13, MSAA = 14, AF = 15, AUDIO = 16, RESET = 17, AGENT = 18;
        private static final int FPS_LIMIT = 19, SPEED_FOV = 20, CHASE_LAG = 21;
        private static final int WORLD = 22, REVISION = 23;
        private static final String[] WORLDS = {"", "Tokyo Bay", "Tokyo", "Local map", "Invalid map"};
        // Palette and packed geometry come from panel.rs. Build paths once;
        // only the active route and the world-to-screen transform change.
        private static final int[] ROAD = {
            0xffb4cce0, 0xffffca62, 0xff44ddda, 0xffbdabf7, 0xff87c995, 0xffd69061, 0xfff09cb5,
            0xff66b9b6, 0xffb4895e, 0xffff719d, 0xffffd46b, 0xff69dbff, 0xffb9dd77, 0xffe69259,
            0xffc2a2ff, 0xffcedfff, 0xffffcc83, MINT, MINT
        };
        private static final String[] AREA = {
            "CIRCUIT", "MILE", "ELECTRIC", "OLD TOWN", "RURAL", "GRAVEL", "HILL", "PROVING GROUND",
            "GRAVEL PAD", "ARCADE", "TEMPLE", "HARBOR", "FIELDS", "TRAIL", "PASS", "SUMMIT", "BEACH",
            "TOKYO", "LOCAL MAP"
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
        private final Path buildings = new Path(), fences = new Path(), water = new Path();
        private final Path flyover = new Path(), landmarks = new Path(), sand = new Path();
        private float flyoverWidth;
        private final ArrayList<Street> streets = new ArrayList<>();
        private float zoom;
        private long previousFrame;

        private int displayed = -1, failed = -1;
        private Bitmap district;
        private float west, north, pixelsPerMeter;

        // Cache at most 2048² pixels per district. Replaying tens of thousands
        // of path segments on every UI frame would starve touch and telemetry.
        private void buildDistrict(float[] points) {
            float east = -Float.MAX_VALUE, south = -Float.MAX_VALUE;
            west = north = Float.MAX_VALUE;
            for (int i = 1; i + 5 < points.length; i += 6) {
                float margin = points[i + 1] / 2 + 2;
                west = Math.min(west, Math.min(points[i + 2], points[i + 4]) - margin);
                east = Math.max(east, Math.max(points[i + 2], points[i + 4]) + margin);
                north = Math.min(north, Math.min(points[i + 3], points[i + 5]) - margin);
                south = Math.max(south, Math.max(points[i + 3], points[i + 5]) + margin);
            }
            pixelsPerMeter = Math.min(3f, 2048f / Math.max(east - west, south - north));
            int width = Math.min(2048, (int) Math.ceil((east - west) * pixelsPerMeter));
            int height = Math.min(2048, (int) Math.ceil((south - north) * pixelsPerMeter));
            Bitmap image = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
            image.setDensity(Bitmap.DENSITY_NONE); // Meter scale is independent of the display density.
            Canvas c = new Canvas(image);
            c.scale(pixelsPerMeter, pixelsPerMeter);
            c.translate(-west, -north);
            Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
            pen.setStrokeCap(Paint.Cap.ROUND);
            for (int i = 1; i + 5 < points.length; i += 6) {
                pen.setColor(ROAD[(int) points[i]]);
                pen.setStrokeWidth(Math.max(1.5f / pixelsPerMeter, points[i + 1]));
                c.drawLine(points[i + 2], points[i + 3], points[i + 4], points[i + 5], pen);
            }
            district = image;
        }

        private void buildMap(float[] points) {
            circuit.rewind();
            bridge.rewind();
            markings.rewind();
            grid.rewind();
            buildings.rewind();
            fences.rewind();
            water.rewind();
            sand.rewind();
            landmarks.rewind();
            flyover.rewind();
            flyoverWidth = 0;
            streets.clear();
            district = null;
            previousFrame = 0;
            for (int offset = -1000; offset <= 1000; offset += 50) {
                grid.moveTo(offset, -1000); grid.lineTo(offset, 1000);
                grid.moveTo(-1000, offset); grid.lineTo(1000, offset);
            }
            if (points[0] == 0) {
                buildDistrict(points);
                return;
            }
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
                if (kind == -1 || kind == -5) {
                    // Reconstruct each rectangular footprint from its full
                    // depth vector and the width perpendicular to it.
                    float x = points[i+2], z = points[i+3];
                    float dx = points[i+4] * 0.5f, dz = points[i+5] * 0.5f;
                    float ratio = width * 0.5f / (float) Math.hypot(dx, dz);
                    float wx = dx * ratio, wz = dz * ratio;
                    buildings.moveTo(x + dx - wz, z + dz + wx);
                    buildings.lineTo(x + dx + wz, z + dz - wx);
                    buildings.lineTo(x - dx + wz, z - dz - wx);
                    buildings.lineTo(x - dx - wz, z - dz + wx);
                    buildings.close();
                    if (kind == -5) {
                        landmarks.moveTo(x, z - 7);
                        landmarks.lineTo(x + 7, z);
                        landmarks.lineTo(x, z + 7);
                        landmarks.lineTo(x - 7, z);
                        landmarks.close();
                    }
                    continue;
                }
                if (kind == -2) {
                    fences.moveTo(points[i+2], points[i+3]);
                    fences.lineTo(points[i+4], points[i+5]);
                    continue;
                }
                if (kind == -3 || kind == -6) {
                    Path surface = kind == -3 ? water : sand;
                    surface.addRect(points[i+2], points[i+3], points[i+4], points[i+5], Path.Direction.CW);
                    continue;
                }
                if (kind == -4) {
                    flyover.moveTo(points[i+2], points[i+3]);
                    flyover.lineTo(points[i+4], points[i+5]);
                    flyoverWidth = width;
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
        }

        private final char[] digits = new char[16];
        private static final String[] LABELS = {
            "FPS", "FRAME · ms", "PHYSICS · Hz", "STEP · ms",
            "INPUT · ms", "RPM", "SLIP · °", "STEER · °"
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

            if (district != null) {
                c.translate(west, north);
                c.scale(1 / pixelsPerMeter, 1 / pixelsPerMeter);
                ink.setFilterBitmap(true);
                c.drawBitmap(district, 0, 0, ink);
            } else {
                drawPractice(c);
            }
            c.restore();
            stroke(c, arrow, BG, 8);
            ink.setStyle(Paint.Style.FILL);
            ink.setColor(ORANGE);
            c.drawPath(arrow, ink);
            c.restore();

            float bar = 50 * zoom;
            ink.setColor(BG);
            c.drawRoundRect(44, bottom - 53, 126 + bar, bottom - 16, 10, 10, ink);
            label(c, "50 m", 56, bottom - 28, 18, TEXT);
            ink.setStrokeWidth(3);
            c.drawLine(110, bottom - 34, 110 + bar, bottom - 34, ink);
            c.drawLine(110, bottom - 40, 110, bottom - 29, ink);
            c.drawLine(110 + bar, bottom - 40, 110 + bar, bottom - 29, ink);
            if (data[SAMPLES] > 0) {
                ink.setColor(BG);
                c.drawRoundRect(720, bottom - 53, 855, bottom - 16, 10, 10, ink);
                ink.setTextAlign(Paint.Align.RIGHT);
                value(c, DISTANCE, 0, 812, bottom - 28, 20, ROUTE);
                ink.setTextAlign(Paint.Align.LEFT);
                label(c, "m", 819, bottom - 28, 18, TEXT);
            }
        }

        private void drawPractice(Canvas c) {
            ink.setStyle(Paint.Style.FILL);
            ink.setColor(0xff164461);
            c.drawPath(water, ink);
            ink.setColor(0xff634f41);
            c.drawPath(sand, ink);
            ink.setColor(0xff32465d);
            c.drawPath(buildings, ink);
            stroke(c, buildings, 0xff65819e, 1.3f / zoom);
            stroke(c, landmarks, BG, 4 / zoom);
            ink.setStyle(Paint.Style.FILL);
            ink.setColor(0xffffdc88);
            c.drawPath(landmarks, ink);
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
                    // Negative widths encode flat-ended pads.
                    ink.setStrokeCap(s.width < 0 ? Paint.Cap.BUTT : Paint.Cap.ROUND);
                    float width = Math.abs(s.width);
                    if (layer == 0) stroke(c, s.path, BG, width + 5 / zoom);
                    else stroke(c, s.path, ROAD[s.kind], width);
                }
            }
            ink.setStrokeCap(Paint.Cap.BUTT);
            stroke(c, flyover, BG, flyoverWidth + 6 / zoom);
            stroke(c, flyover, 0xfff2f9ff, flyoverWidth);
            stroke(c, bridge, BG, 16 + 6 / zoom);
            stroke(c, bridge, 0xfff2f9ff, 16);
            stroke(c, markings, 0x88091c32, 1.7f / zoom);
            gate(c, START, MINT, "START");
            gate(c, FINISH, ROAD[1], "FINISH");
            if (data[SAMPLES] > 0) {
                navigation.rewind();
                navigation.moveTo(data[0], data[1]);
                for (int i = 0; i < data[SAMPLES]; i++) {
                    navigation.lineTo(data[HEADER + 2*i], data[HEADER + 2*i + 1]);
                }
                stroke(c, navigation, BG, 12 / zoom);
                stroke(c, navigation, ROUTE, 7 / zoom);
                ink.setStyle(Paint.Style.FILL);
                ink.setColor(BG);
                c.drawCircle(data[PIN_X], data[PIN_Z], 14 / zoom, ink);
                ink.setColor(ROUTE);
                c.drawCircle(data[PIN_X], data[PIN_Z], 10 / zoom, ink);
            }
        }

        private static final int RESET_ROW = 7, WORLD_ROW = 8;
        private int menuRows() { return data[WORLD] == 0 ? WORLD_ROW : WORLD_ROW + 1; }
        private float menuPitch() { return 0.816f * panelHeight() / menuRows(); }

        private static final String[] ACTIONS = {
            "Resume", "Anti-aliasing", "Anisotropy", "Sound", "FPS limit", "Speed FOV", "Chase lag", "Return to start", "World"
        };
        private static final String[] HINTS = {
            "", "MSAA · Object edges", "Textures viewed at an angle", "Engine and tires",
            "Maximum frames per second", "View widening at speed", "Delay when following a slide", "", "Switch and return to the start"
        };
        private static final int AMBER = 0xffffcc6a;
        private static final float MENU_TOP = 0.125f, GAP = 7;
        private int pressedRow = -1, pressedDelta;

        private int hitRow(float x, float y) {
            if (x < 26 || x >= 874 || y < 0) return -1;
            float pitch = menuPitch();
            int row = (int) (y / pitch);
            return row < menuRows() && y - row * pitch < pitch - GAP ? row : -1;
        }

        private float panelScale() {
            return Math.min(getWidth() / 900f, getHeight() / 640f);
        }

        private float panelHeight() {
            return Math.min(1060, getHeight() / panelScale());
        }

        @Override public boolean onTouchEvent(MotionEvent e) {
            if (data[MENU] == 0 || data[AGENT] != 0) return false;
            float scale = panelScale(), h = panelHeight();
            float x = (e.getX() - getWidth() * .5f) / scale + 450;
            float y = (e.getY() - getHeight() * .5f) / scale + h * (.5f - MENU_TOP);
            int row = hitRow(x, y);
            int delta = row > 0 && row != RESET_ROW && x >= 554
                    ? (x < 655 ? -1 : x >= 762 ? 1 : 0) : 0;
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    pressedRow = row;
                    pressedDelta = delta;
                    break;
                case MotionEvent.ACTION_UP:
                    if (row >= 0 && row == pressedRow && delta == pressedDelta
                            && !(row == 1 && data[MSAA] == 0 || row == 2 && data[AF] == 0)) {
                        menuTap(row, delta, (int) data[REVISION]);
                    }
                    pressedRow = -1;
                    break;
                case MotionEvent.ACTION_CANCEL:
                case MotionEvent.ACTION_POINTER_DOWN:
                    pressedRow = -1;
                    break;
                default:
                    break;
            }
            return true;
        }

        private void chevron(Canvas c, float x, float y, int direction, int color) {
            ink.setColor(color);
            ink.setStrokeWidth(5);
            c.drawLine(x - direction * 6, y - 11, x + direction * 5, y, ink);
            c.drawLine(x - direction * 6, y + 11, x + direction * 5, y, ink);
        }

        private String setting(int row) {
            if (row == WORLD_ROW) return WORLDS[(int) data[WORLD]];
            if (row == 3) return data[AUDIO] == 1 ? "On" : "Off";
            if (row == 4) return data[FPS_LIMIT] == 0 ? "Auto" : Integer.toString((int) data[FPS_LIMIT]);
            if (row == 5 || row == 6) return (int) data[row == 5 ? SPEED_FOV : CHASE_LAG] + "%";
            float value = data[row == 1 ? MSAA : AF];
            return value == 4 ? "4×" : value == 2 ? "2×" : "Off";
        }

        private void drawPause(Canvas c, float h) {
            int area = (int) data[12];
            float header = h * MENU_TOP / 2;
            ink.setStyle(Paint.Style.FILL);
            ink.setColor(MINT);
            c.drawRect(40, header - 21, 51, header + 21, ink);
            c.drawRect(61, header - 21, 72, header + 21, ink);
            label(c, "Paused", 98, header + 17, 49, TEXT);
            ink.setTextAlign(Paint.Align.RIGHT);
            label(c, AREA[area], 864, header + 8, 24, ROAD[area]);
            float pitch = menuPitch();
            for (int i = 0; i < menuRows(); i++) {
                float top = h * MENU_TOP + i * pitch;
                float mid = top + (pitch - GAP) / 2;
                boolean selected = i + 1 == data[MENU];
                boolean resetRow = i == RESET_ROW;
                boolean reset = resetRow && data[RESET] != 0;
                boolean enabled = !(i == 1 && data[MSAA] == 0 || i == 2 && data[AF] == 0);
                int accent = reset ? AMBER : MINT;
                int fg = selected ? BG : resetRow ? AMBER : TEXT;
                int sub = selected ? 0xff204b50 : SOFT;
                ink.setColor(selected ? accent : TILE);
                c.drawRoundRect(26, top, 874, top + pitch - GAP, 15, 15, ink);
                ink.setTextAlign(Paint.Align.LEFT);
                if (i == 0 || resetRow) {
                    label(c, reset ? "Confirm reset" : ACTIONS[i], 60, mid + 11, 32, fg);
                    if (reset) {
                        ink.setTextAlign(Paint.Align.RIGHT);
                        label(c, "Press again", 838, mid + 9, 24, fg);
                    } else {
                        chevron(c, 820, mid, 1, fg);
                    }
                    continue;
                }
                label(c, ACTIONS[i], 60, mid - 3, 28, fg);
                label(c, HINTS[i], 60, mid + 21, 19, sub);
                ink.setTextAlign(Paint.Align.CENTER);
                if (!enabled) {
                    label(c, "Unavailable", 708, mid + 9, 24, sub);
                    continue;
                }
                chevron(c, 605, mid, -1, fg);
                chevron(c, 812, mid, 1, fg);
                label(c, setting(i), 708, mid + 10, i == WORLD_ROW ? 24 : 32, selected ? BG : MINT);
            }
            ink.setTextAlign(Paint.Align.CENTER);
            if (data[AGENT] != 0) {
                label(c, "AI AGENT IN CONTROL", 450, .975f * h, 24, AMBER);
            } else {
                label(c, "D-pad   ·   A  Select   ·   B / START  Back", 450, .975f * h, 23, SOFT);
            }
            ink.setTextAlign(Paint.Align.LEFT);
        }

        @Override protected void onDraw(Canvas c) {
            if (!isShown() || getWindowVisibility() != VISIBLE) return;
            postInvalidateDelayed(33);
            c.drawColor(BG);
            float oldWorld = data[WORLD], oldRevision = data[REVISION];
            if (!readPanel(data, displayed)) {
                pressedRow = -1;
                return;
            }
            int revision = (int) data[REVISION];
            if (data[MENU] == 0 || data[AGENT] != 0 || oldWorld != data[WORLD] || oldRevision != revision) {
                pressedRow = -1;
            }
            if (data[MENU] == 0 && displayed != revision) {
                if (revision == failed) return;
                try {
                    float[] points = route(revision);
                    if (points == null) return;
                    if (points.length < 6) {
                        // A triangle map can omit minimap spans. Keep the main HUD.
                        failed = revision;
                        return;
                    }
                    buildMap(points);
                    displayed = revision;
                } catch (OutOfMemoryError | IllegalArgumentException error) {
                    failed = revision;
                    android.util.Log.w("JapanHorizon", "Lower map unavailable", error);
                    return;
                }
            }
            float scale = panelScale(), h = panelHeight();
            c.save();
            c.translate((getWidth() - 900 * scale) / 2, (getHeight() - h * scale) / 2);
            c.scale(scale, scale);
            if (data[MENU] > 0) {
                drawPause(c, h);
                c.restore();
                return;
            }
            ink.setColor(ORANGE);
            c.drawRect(28, 30, 36, 71, ink);
            label(c, "JAPAN HORIZON", 52, 61, 32, TEXT);
            int kind = (int) data[12];
            ink.setColor(ROAD[kind]);
            c.drawCircle(346, 52, 7, ink);
            label(c, AREA[kind], 366, 60, 21, ROAD[kind]);
            ink.setTextAlign(Paint.Align.RIGHT);
            value(c, 9, 0, 793, 70, 59, TEXT);
            label(c, "KM/H", 872, 68, 22, SOFT);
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
